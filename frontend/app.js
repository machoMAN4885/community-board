// 우리집 보드 프론트엔드. 서버 API(/api/...)와 통신한다.
// 상태 변화는 모두 서버에서 일어나고, 화면은 서버 데이터를 다시 받아 그린다.

const $ = (s) => document.querySelector(s);
const esc = (s) =>
  String(s ?? "").replace(
    /[&<>"']/g,
    (c) =>
      ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[
        c
      ],
  );

// ---------- 저장 (이 휴대폰에만) ----------
const store = {
  get(k) {
    try {
      return localStorage.getItem(k);
    } catch (_) {
      return null;
    }
  },
  set(k, v) {
    try {
      localStorage.setItem(k, v);
    } catch (_) {}
  },
};

// 링크의 ?t=토큰 을 기억하고 주소창에서는 지움
(() => {
  const url = new URL(location.href);
  const t = url.searchParams.get("t");
  if (t) {
    store.set("fb_token", t);
    url.searchParams.delete("t");
    history.replaceState(null, "", url.pathname + url.search + url.hash);
  }
})();

const state = {
  token: store.get("fb_token") || "",
  me: store.get("fb_me") || "",
  tab: "shop",
  filter: "all",
  members: [],
  locations: [],
  pushKey: "",
  requests: [],
  done: [],
  goals: [],
  archive: [],
  retro: null, // { idx, results: {member_id: {result, comment}} }
};

const today = new Date();
const YEAR = today.getFullYear();
const MONTH = today.getMonth() + 1;
const MONTH_LABEL = `${YEAR}년 ${MONTH}월`;

function lastSaturday(y, m) {
  // m: 1~12
  const d = new Date(y, m, 0);
  d.setDate(d.getDate() - ((d.getDay() + 1) % 7));
  return d;
}
const RETRO_DATE = lastSaturday(YEAR, MONTH);

// ---------- API ----------
class ApiError extends Error {
  constructor(status, msg) {
    super(msg);
    this.status = status;
  }
}

async function api(method, path, body) {
  const res = await fetch(path, {
    method,
    headers: {
      "Content-Type": "application/json",
      "X-Family-Token": state.token,
      "X-Member-Id": state.me,
    },
    body: body === undefined ? undefined : JSON.stringify(body),
  });
  const notified = (res.headers.get("X-Notified") || "")
    .split(",")
    .filter(Boolean);
  if (notified.length) toast(`🔔 ${names(notified)}에게 알림을 보냈어요`);
  if (res.status === 204) return null;
  const data = await res.json().catch(() => null);
  if (!res.ok) {
    const detail = data && data.detail;
    const msg =
      typeof detail === "string"
        ? detail
        : "요청을 처리하지 못했어요. 다시 시도해 주세요.";
    throw new ApiError(res.status, msg);
  }
  return data;
}

async function run(fn) {
  try {
    await fn();
  } catch (e) {
    if (e instanceof ApiError && (e.status === 401 || e.status === 429)) {
      state.token = "";
      renderGate(e.message);
      return;
    }
    toast(e.message || "네트워크 연결을 확인해 주세요.");
  }
}

// ---------- 헬퍼 ----------
const mem = (id) =>
  state.members.find((m) => m.id === id) || { id, name: "?", color: "--muted" };
const locName = (id) =>
  (state.locations.find((l) => l.id === id) || {}).name || "";
const dot = (id) => {
  const m = mem(id);
  return `<span class="dot" style="background:var(${m.color})">${esc(m.name[0])}</span>`;
};
const names = (ids) => ids.map((i) => mem(i).name).join("·");
// 받침 있으면 '이', 없으면 '가' (새열이 / 엄마가)
const iga = (name) => {
  const c = name.charCodeAt(name.length - 1);
  return c >= 0xac00 && c <= 0xd7a3 && (c - 0xac00) % 28 ? "이" : "가";
};

function ago(iso) {
  if (!iso) return "";
  const d = new Date(iso);
  const diff = (Date.now() - d) / 1000;
  if (diff < 60) return "방금";
  if (diff < 3600) return `${Math.floor(diff / 60)}분 전`;
  const sameDay = d.toDateString() === new Date().toDateString();
  const hm = `${String(d.getHours()).padStart(2, "0")}:${String(d.getMinutes()).padStart(2, "0")}`;
  if (sameDay) return `오늘 ${hm}`;
  const y = new Date();
  y.setDate(y.getDate() - 1);
  if (d.toDateString() === y.toDateString()) return `어제 ${hm}`;
  return `${d.getMonth() + 1}/${d.getDate()}`;
}

let tt;
function toast(msg) {
  const t = $("#toast");
  t.textContent = msg;
  t.hidden = false;
  clearTimeout(tt);
  tt = setTimeout(() => (t.hidden = true), 2400);
}

// ---------- 데이터 불러오기 ----------
async function loadAll() {
  const [reqs, done, goals, archive] = await Promise.all([
    api("GET", "/api/requests?state=active"),
    api("GET", "/api/requests?state=done"),
    api("GET", `/api/goals?year=${YEAR}&month=${MONTH}`),
    api("GET", "/api/retros"),
  ]);
  Object.assign(state, { requests: reqs, done, goals, archive });
}

async function boot() {
  if (!state.token) return renderGate();
  await run(async () => {
    const b = await api("GET", "/api/bootstrap");
    Object.assign(state, {
      members: b.members,
      locations: b.locations,
      pushKey: b.push_public_key,
    });
    $("#subtitle").textContent = `가족 ${b.members.length}명`;
    if (!state.members.some((m) => m.id === state.me)) {
      state.me = "";
      renderShell();
      return sheetWho(true);
    }
    await loadAll();
    renderShell();
  });
}

// 다른 가족이 바꾼 내용을 반영: 화면으로 돌아올 때 + 30초마다
document.addEventListener("visibilitychange", () => {
  if (!document.hidden && state.me && !state.retro) refresh();
});
setInterval(() => {
  if (!document.hidden && state.me && !state.retro && !$("#layer").innerHTML)
    refresh();
}, 30000);
async function refresh() {
  // 비밀번호가 없거나 틀린 상태(가족 비밀번호 화면)에서는 자동 새로고침을 하지 않음
  // → 틀린 비밀번호로 계속 요청해서 접속이 막히는 것 방지
  if (!state.token) return;
  await run(async () => {
    await loadAll();
    render();
  });
}

// ---------- 화면 ----------
function renderGate(err) {
  $("#tabs").hidden = true;
  $("#btnMe").hidden = true;
  $("#btnLog").hidden = true;
  $("#view").innerHTML = `
    <div class="gate">
      <h2>가족 비밀번호가 필요해요</h2>
      <p class="note" style="margin-top:0">단톡방에 올라온 링크로 들어오면 자동으로 입력돼요.</p>
      <label class="lbl" for="tokenIn" style="display:block;font-size:14px;color:var(--ink2);margin:16px 0 8px">가족 비밀번호</label>
      <input class="field" id="tokenIn" inputmode="numeric" autocomplete="off">
      ${err ? `<div class="err">${esc(err)}</div>` : ""}
      <button class="btn btn-primary btn-add" style="margin-top:16px" type="button" data-act="save-token">들어가기</button>
    </div>`;
}

function renderShell() {
  $("#tabs").hidden = false;
  $("#btnMe").hidden = false;
  $("#btnLog").hidden = false;
  render();
}

function render() {
  if (!state.me) return;
  const m = mem(state.me);
  $("#btnMe").innerHTML = `${dot(m.id)}${esc(m.name)}`;
  document
    .querySelectorAll(".tab")
    .forEach((b) =>
      b.setAttribute("aria-selected", b.dataset.tab === state.tab),
    );
  $("#view").innerHTML =
    state.tab === "shop"
      ? viewShop()
      : state.tab === "goal"
        ? viewGoal()
        : viewRetro();
}

// ----- 장보기 -----
function viewShop() {
  const f = state.filter;
  const active = state.requests.filter((r) => f === "all" || r.type === f);
  const byLoc = state.locations
    .map((l) => [l, active.filter((r) => r.location_id === l.id)])
    .filter(([, a]) => a.length);
  const flt = (v, l) =>
    `<button class="filter" type="button" data-act="filter" data-v="${v}" aria-pressed="${f === v}">${l}</button>`;
  return `
  <div class="row-gap">${flt("all", "전체")}${flt("need", "부족해요")}${flt("want", "먹고싶어요")}</div>
  <div class="section-hd"><h2>사야 할 것 ${active.length}개</h2>${state.requests.length ? `<button class="btn btn-sm surface-ghost" type="button" data-act="share-list">톡방에 공유</button>` : ""}</div>
  ${
    byLoc.length
      ? byLoc
          .map(
            ([l, a]) =>
              `<div class="loc"><div class="loc-name">${esc(l.name)}</div>${a.map(itemRow).join("")}</div>`,
          )
          .join("")
      : `<div class="empty">요청이 없어요. 떨어진 게 생기면 아래 버튼으로 올려주세요.</div>`
  }
  <button class="btn btn-primary btn-add" type="button" data-act="add-req">요청 올리기</button>
  ${state.done.length ? `<details class="done-list"><summary>최근 산 것 ${state.done.length}개</summary>${state.done.map((r) => `<div class="done-item">${esc(r.item)} · ${esc(mem(r.assignee_id).name)} · ${ago(r.completed_at)}</div>`).join("")}</details>` : ""}`;
}

function itemRow(r) {
  const tag = `<span class="tag ${r.type}">${r.type === "need" ? "부족해요" : "먹고싶어요"}</span>`;
  let action,
    meta = `${esc(mem(r.requester_id).name)} 요청 · ${ago(r.created_at)}`;
  const del =
    r.requester_id === state.me
      ? `<button class="btn btn-ghost btn-sm" type="button" data-act="del-req" data-id="${r.id}" aria-label="${esc(r.item)} 요청 지우기">지우기</button>`
      : "";
  if (r.status === "open") {
    action = `<div class="item-actions">${del}<button class="btn btn-primary btn-sm" type="button" data-act="claim" data-id="${r.id}">내가 살게</button></div>`;
  } else if (r.assignee_id === state.me) {
    meta = `내가 사기로 함 · ${esc(mem(r.requester_id).name)} 요청`;
    action = `<div class="item-actions"><button class="btn btn-ghost btn-sm" type="button" data-act="unclaim" data-id="${r.id}">취소</button><button class="btn btn-primary btn-sm" type="button" data-act="done" data-id="${r.id}">샀어요</button></div>`;
  } else {
    {
      const n = mem(r.assignee_id).name;
      meta = `${esc(n)}${iga(n)} 사기로 함`;
    }
    action = `<span class="item-meta">${dot(r.assignee_id)}</span>`;
  }
  return `<div class="item"><div class="item-main"><div class="item-title">${esc(r.item)} ${tag}</div><div class="item-meta">${meta}</div></div>${action}</div>`;
}

// ----- 목표 -----
function dday() {
  const t = new Date();
  t.setHours(0, 0, 0, 0);
  return Math.round((RETRO_DATE - t) / 864e5);
}
function viewGoal() {
  const d = dday();
  const mine = state.goals.some((g) => g.member_id === state.me);
  const sorted = [...state.goals].sort(
    (a, b) => (b.member_id === state.me) - (a.member_id === state.me),
  );
  const missing = state.members.filter(
    (m) => !state.goals.some((g) => g.member_id === m.id),
  );
  return `
  <div class="dday"><div><div class="k">${MONTH_LABEL} 회고 외식</div><div class="v">${RETRO_DATE.getMonth() + 1}월 ${RETRO_DATE.getDate()}일 토요일 저녁</div></div><strong>${d > 0 ? "D-" + d : d === 0 ? "오늘" : "지남"}</strong></div>
  <div class="section-hd"><h2>${MONTH_LABEL} 목표</h2>${mine ? "" : `<button class="btn btn-sm surface-ghost" type="button" data-act="add-goal">내 목표 추가</button>`}</div>
  ${sorted.length ? sorted.map(goalCard).join("") : `<div class="empty">아직 이번 달 목표가 없어요. 먼저 올려보세요.</div>`}
  ${missing.length && sorted.length ? `<p class="note" style="padding:0 4px">${esc(names(missing.map((m) => m.id)))}는 아직 목표를 안 올렸어요.</p>` : ""}`;
}

function goalCard(g) {
  const m = mem(g.member_id),
    mine = g.member_id === state.me,
    cheered = g.cheers.includes(state.me);
  return `<div class="goal" style="--mc:var(${m.color})">
    <div class="goal-hd"><div class="goal-who">${dot(m.id)}${esc(m.name)}${mine ? ' <span class="goal-yearly">(나)</span>' : ""}</div>${g.yearly_title ? `<div class="goal-yearly">올해 · ${esc(g.yearly_title)}</div>` : ""}</div>
    <div class="goal-title">${esc(g.title)}</div>
    <div class="bar"><i style="width:${g.progress}%"></i></div>
    <div class="goal-foot"><span>${g.progress}%</span>
      ${mine ? `<span>👏 ${g.cheers.length}</span>` : `<button class="cheer" type="button" data-act="cheer" data-id="${g.id}" aria-pressed="${cheered}">👏 ${g.cheers.length}</button>`}</div>
    ${g.memo && !mine ? `<div class="goal-memo">${esc(g.memo)}</div>` : ""}
    ${
      mine
        ? `<div class="mine-edit">
      <label for="prog-${g.id}" class="goal-yearly">진행률 바꾸기</label>
      <input type="range" id="prog-${g.id}" min="0" max="100" step="10" value="${g.progress}" data-act="prog" data-id="${g.id}">
      <input class="field" id="memo-${g.id}" maxlength="120" placeholder="한 줄 메모 (가족에게 보여요)" value="${esc(g.memo)}" data-act="memo" data-id="${g.id}">
    </div>`
        : ""
    }
  </div>`;
}

// ----- 회고 -----
const RES = {
  ok: { l: "달성", e: "🎉" },
  half: { l: "절반", e: "🙂" },
  next: { l: "다음 달에", e: "🌱" },
};
function viewRetro() {
  const r = state.retro;
  if (!r) {
    const done = state.archive.find(
      (a) => a.year === YEAR && a.month === MONTH,
    );
    return `
    <div class="dday"><div><div class="k">휴대폰 하나로 돌려보세요</div><div class="v">${MONTH_LABEL} 회고</div></div>
    <button class="btn btn-primary btn-sm" type="button" data-act="retro-start" ${state.goals.length ? "" : "disabled"}>${done ? "다시 하기" : "회고 시작"}</button></div>
    ${state.goals.length ? "" : `<p class="note" style="padding:0 4px">이번 달 목표가 있어야 회고를 시작할 수 있어요.</p>`}
    <div class="section-hd"><h2>지난 회고</h2></div>
    ${
      state.archive.length
        ? state.archive
            .map(
              (a) =>
                `<div class="arch"><div class="loc-name">${a.year}년 ${a.month}월</div>${a.entries
                  .map(
                    (x) => `
      <div class="arch-row">${dot(x.member_id)}<div style="min-width:0">${esc(x.goal_title || "목표 없음")}<small>${esc(x.comment)}</small></div><span class="res ${x.result === "ok" ? "ok" : ""}">${RES[x.result].e} ${RES[x.result].l}</span></div>`,
                  )
                  .join("")}</div>`,
            )
            .join("")
        : `<div class="empty">첫 회고를 마치면 여기에 쌓여요.</div>`
    }`;
  }
  const g = state.goals[r.idx],
    m = mem(g.member_id),
    cur = r.results[g.member_id] || {};
  const last = r.idx === state.goals.length - 1;
  return `
  <div class="retro-card" style="--mc:var(${m.color})">
    <div class="retro-step">${r.idx + 1} / ${state.goals.length}</div>
    <div class="retro-name">${dot(m.id)}${esc(m.name)}</div>
    <div class="retro-goal">${esc(g.title)}</div>
    <div class="goal-yearly">진행률 ${g.progress}%${g.memo ? " · " + esc(g.memo) : ""}</div>
    <div class="result-opts">${Object.entries(RES)
      .map(
        ([k, v]) =>
          `<button class="ropt" type="button" data-act="ropt" data-v="${k}" aria-pressed="${cur.result === k}"><span>${v.e}</span>${v.l}</button>`,
      )
      .join("")}</div>
    <input class="field" id="rcomment" maxlength="120" placeholder="한 줄 코멘트 (선택)" value="${esc(cur.comment || "")}">
    <div class="sheet-actions">
      ${r.idx > 0 ? `<button class="btn btn-ghost" type="button" data-act="rprev">이전</button>` : `<button class="btn btn-ghost" type="button" data-act="rcancel">그만하기</button>`}
      <button class="btn btn-primary" type="button" data-act="${last ? "rfinish" : "rnext"}" ${cur.result ? "" : "disabled"}>${last ? "회고 마치기" : "다음 사람"}</button>
    </div>
  </div>`;
}

// ---------- 시트 ----------
function openSheet(html, locked) {
  $("#layer").innerHTML =
    `<div class="scrim" ${locked ? "" : 'data-act="close-scrim"'}><div class="sheet" role="dialog" aria-modal="true">${html}</div></div>`;
}
function closeSheet() {
  $("#layer").innerHTML = "";
}

function sheetWho(first) {
  openSheet(
    `<h3>누구세요?</h3><div class="who-grid">${state.members.map((m) => `<button class="who" type="button" data-act="pick-me" data-v="${m.id}" aria-pressed="${state.me === m.id}">${dot(m.id)}${esc(m.name)}</button>`).join("")}</div>
  <p class="note">${first ? "처음 한 번만 고르면 이 휴대폰에 기억돼요." : "이 휴대폰을 쓰는 사람을 바꿔요."}</p>`,
    first,
  );
}

function pushSupported() {
  return (
    "serviceWorker" in navigator && "PushManager" in window && state.pushKey
  );
}
async function sheetMe() {
  let pushOn = false;
  if (pushSupported()) {
    try {
      const reg = await navigator.serviceWorker.getRegistration();
      pushOn = !!(reg && (await reg.pushManager.getSubscription()));
    } catch (_) {}
  }
  openSheet(`<h3>내 설정</h3>
    <div class="settings-row"><div>사용자<small>${esc(mem(state.me).name)}</small></div><button class="btn btn-ghost btn-sm" type="button" data-act="who">바꾸기</button></div>
    <div class="settings-row"><div>알림<small>${pushSupported() ? (pushOn ? "이 휴대폰에서 받는 중" : "꺼져 있어요") : "이 서버나 브라우저에서는 아직 지원하지 않아요"}</small></div>
      ${pushSupported() ? `<button class="btn ${pushOn ? "btn-ghost" : "btn-primary"} btn-sm" type="button" data-act="${pushOn ? "push-off" : "push-on"}">${pushOn ? "끄기" : "켜기"}</button>` : ""}</div>
    <p class="note">아이폰은 공유 버튼 → "홈 화면에 추가"로 설치한 뒤에 알림을 켤 수 있어요.</p>
    <div class="sheet-actions"><button class="btn btn-ghost" style="flex:1" type="button" data-act="close">닫기</button></div>`);
}

let draft = {};
function sheetAddReq() {
  draft = { location_id: state.locations[0]?.id, type: "need" };
  const pick = (k, v, l) =>
    `<button class="pick" type="button" data-act="draft" data-k="${k}" data-v="${v}" aria-pressed="${draft[k] === v}">${esc(l)}</button>`;
  openSheet(`<h3>요청 올리기</h3>
    <label class="lbl" for="reqItem">무엇이 필요해요?</label>
    <input class="field" id="reqItem" maxlength="60" placeholder="예: 치약, 계란 한 판" autocomplete="off">
    <label class="lbl">어디에?</label><div class="row-gap">${state.locations.map((l) => pick("location_id", l.id, l.name)).join("")}</div>
    <label class="lbl">종류</label><div class="row-gap">${pick("type", "need", "부족해요")}${pick("type", "want", "먹고싶어요")}</div>
    <div class="sheet-actions"><button class="btn btn-ghost" type="button" data-act="close">취소</button><button class="btn btn-primary" type="button" data-act="submit-req">올리기</button></div>`);
  setTimeout(() => $("#reqItem")?.focus(), 50);
}

function sheetAddGoal() {
  openSheet(`<h3>${MONTH_LABEL} 내 목표</h3>
    <label class="lbl" for="gYear">올해 큰 목표 (선택)</label><input class="field" id="gYear" maxlength="80" placeholder="예: 자격증 2개">
    <label class="lbl" for="gTitle">이번 달 목표</label><input class="field" id="gTitle" maxlength="80" placeholder="예: 정보처리기사 필기">
    <div class="sheet-actions"><button class="btn btn-ghost" type="button" data-act="close">취소</button><button class="btn btn-primary" type="button" data-act="submit-goal">저장</button></div>`);
  setTimeout(() => $("#gTitle")?.focus(), 50);
}

function sheetShare(title, body) {
  const text = `${title}\n${body}\n\n${location.origin}${location.pathname}`;
  const canShare = !!navigator.share;
  openSheet(`<h3>톡방에 공유</h3>
    <div class="share-card"><div class="sc-top">${esc(title)}</div><pre id="shareText">${esc(body)}</pre><div class="sc-link">우리집 보드에서 보기 ›</div></div>
    <p class="note">${canShare ? '"공유하기"를 누르고 카카오톡 → 가족 단톡방을 고르세요.' : "문구를 복사해서 가족 단톡방에 붙여넣으세요."}</p>
    <div class="sheet-actions"><button class="btn btn-ghost" type="button" data-act="close">닫기</button>
      <button class="btn btn-primary" type="button" data-act="${canShare ? "share" : "copy"}">${canShare ? "공유하기" : "문구 복사"}</button></div>`);
  $("#layer").dataset.share = text;
}

async function sheetLog() {
  await run(async () => {
    const evs = await api("GET", "/api/events?limit=40");
    openSheet(`<h3>이벤트 로그</h3>
      <p class="note" style="margin-top:-6px">가족이 한 일과 알림이 누구에게 갔는지 보여줘요.</p>
      ${
        evs.length
          ? evs
              .map(
                (
                  e,
                ) => `<div class="ev"><div class="ev-hd"><code>${esc(e.name)}</code><time>${ago(e.created_at)}</time></div>
        <div>${esc(mem(e.actor_id).name)} · ${esc(e.payload.item || e.payload.title || (e.payload.month ? e.payload.month + "월 회고" : ""))}</div>
        <div class="ev-to">알림 → ${e.recipients.length ? `<b>${esc(names(e.recipients))}</b>${e.delivered_at ? "" : " (보내는 중)"}` : "없음 (기록만)"}</div></div>`,
              )
              .join("")
          : `<div class="empty" style="margin-top:10px">아직 이벤트가 없어요.</div>`
      }
      <div class="sheet-actions"><button class="btn btn-ghost" style="flex:1" type="button" data-act="close">닫기</button></div>`);
  });
}

function listText() {
  return (
    state.locations
      .map((l) => {
        const a = state.requests.filter((r) => r.location_id === l.id);
        return a.length
          ? `[${l.name}]\n` +
              a
                .map(
                  (r) =>
                    `· ${r.item}${r.assignee_id ? ` (${mem(r.assignee_id).name})` : ""}`,
                )
                .join("\n")
          : "";
      })
      .filter(Boolean)
      .join("\n") || "필요한 게 없어요"
  );
}

// ---------- 웹 푸시 ----------
function b64ToUint8(b64) {
  const pad = "=".repeat((4 - (b64.length % 4)) % 4);
  const raw = atob((b64 + pad).replace(/-/g, "+").replace(/_/g, "/"));
  return Uint8Array.from(raw, (c) => c.charCodeAt(0));
}
async function pushOn() {
  const perm = await Notification.requestPermission();
  if (perm !== "granted")
    return toast("브라우저 설정에서 알림을 허용해 주세요.");
  const reg = await navigator.serviceWorker.register("sw.js");
  await navigator.serviceWorker.ready;
  const sub = await reg.pushManager.subscribe({
    userVisibleOnly: true,
    applicationServerKey: b64ToUint8(state.pushKey),
  });
  await api("POST", "/api/push/subscribe", sub.toJSON());
  toast("알림을 켰어요");
}
async function pushOff() {
  const reg = await navigator.serviceWorker.getRegistration();
  const sub = reg && (await reg.pushManager.getSubscription());
  if (sub) {
    await api("POST", "/api/push/unsubscribe", sub.toJSON());
    await sub.unsubscribe();
  }
  toast("알림을 껐어요");
}

// ---------- 클릭 처리 ----------
document.addEventListener("click", (e) => {
  const tab = e.target.closest(".tab");
  if (tab) {
    state.tab = tab.dataset.tab;
    render();
    return;
  }
  if (e.target.closest("#btnMe")) return sheetMe();
  if (e.target.closest("#btnLog")) return sheetLog();
  const el = e.target.closest("[data-act]");
  if (!el) return;
  const act = el.dataset.act,
    id = Number(el.dataset.id);
  if (act === "close-scrim") {
    if (e.target === el) closeSheet();
    return;
  }
  handlers[act]?.(el, id);
});

async function mutate(fn) {
  await run(async () => {
    await fn();
    await loadAll();
    render();
  });
}

const handlers = {
  close: closeSheet,
  "save-token": () => {
    const t = $("#tokenIn").value.trim();
    if (!t) return;
    state.token = t;
    store.set("fb_token", t);
    boot();
  },
  who: () => sheetWho(false),
  "pick-me": (el) => {
    state.me = el.dataset.v;
    store.set("fb_me", state.me);
    closeSheet();
    run(async () => {
      await loadAll();
      renderShell();
    });
  },
  "push-on": () =>
    run(async () => {
      await pushOn();
      closeSheet();
    }),
  "push-off": () =>
    run(async () => {
      await pushOff();
      closeSheet();
    }),
  filter: (el) => {
    state.filter = el.dataset.v;
    render();
  },

  "add-req": sheetAddReq,
  draft: (el) => {
    const k = el.dataset.k;
    draft[k] = k === "location_id" ? Number(el.dataset.v) : el.dataset.v;
    el.parentElement
      .querySelectorAll(".pick")
      .forEach((b) => b.setAttribute("aria-pressed", b === el));
  },
  "submit-req": async (el) => {
    const item = $("#reqItem").value.trim();
    if (!item) return $("#reqItem").focus();
    el.disabled = true;
    const body = { item, location_id: draft.location_id, type: draft.type };
    await mutate(() => api("POST", "/api/requests", body));
    sheetShare(
      body.type === "need" ? "🧺 장보기 요청" : "😋 먹고 싶어요",
      `${mem(state.me).name}: ${locName(body.location_id)} ${item}`,
    );
  },
  claim: (el, id) => mutate(() => api("POST", `/api/requests/${id}/claim`)),
  unclaim: (el, id) => mutate(() => api("POST", `/api/requests/${id}/unclaim`)),
  done: (el, id) => mutate(() => api("POST", `/api/requests/${id}/complete`)),
  "del-req": (el, id) => {
    // confirm() 대신 버튼을 한 번 더 누르게 함
    if (el.dataset.armed)
      return mutate(() => api("DELETE", `/api/requests/${id}`));
    el.dataset.armed = "1";
    el.textContent = "정말 지우기";
    setTimeout(() => {
      if (el.isConnected) {
        delete el.dataset.armed;
        el.textContent = "지우기";
      }
    }, 3000);
  },
  "share-list": () => sheetShare("🛒 오늘 장보기 목록", listText()),
  share: async () => {
    try {
      await navigator.share({ text: $("#layer").dataset.share });
      closeSheet();
    } catch (_) {}
  },
  copy: (el) => {
    const txt = $("#layer").dataset.share;
    const fallback = () => {
      const n = $("#shareText");
      const s = getSelection();
      const rg = document.createRange();
      rg.selectNodeContents(n);
      s.removeAllRanges();
      s.addRange(rg);
    };
    try {
      navigator.clipboard
        .writeText(txt)
        .then(() => (el.textContent = "복사됨"), fallback);
    } catch (_) {
      fallback();
    }
  },

  "add-goal": sheetAddGoal,
  "submit-goal": async (el) => {
    const title = $("#gTitle").value.trim();
    if (!title) return $("#gTitle").focus();
    el.disabled = true;
    await mutate(() =>
      api("POST", "/api/goals", {
        year: YEAR,
        month: MONTH,
        title,
        yearly_title: $("#gYear").value.trim(),
      }),
    );
    closeSheet();
  },
  cheer: (el, id) => mutate(() => api("POST", `/api/goals/${id}/cheer`)),

  "retro-start": () =>
    run(async () => {
      await api("POST", "/api/retros/start", { year: YEAR, month: MONTH });
      state.retro = { idx: 0, results: {} };
      render();
    }),
  ropt: (el) => {
    const g = state.goals[state.retro.idx];
    state.retro.results[g.member_id] = {
      result: el.dataset.v,
      comment: $("#rcomment").value,
    };
    render();
  },
  rnext: () => {
    saveComment();
    state.retro.idx++;
    render();
  },
  rprev: () => {
    saveComment();
    state.retro.idx--;
    render();
  },
  rcancel: () => {
    state.retro = null;
    render();
  },
  rfinish: async (el) => {
    saveComment();
    el.disabled = true;
    const entries = state.goals.map((g) => ({
      member_id: g.member_id,
      result: "next",
      comment: "",
      ...state.retro.results[g.member_id],
    }));
    await run(async () => {
      await api("POST", "/api/retros", { year: YEAR, month: MONTH, entries });
      const lines = entries.map(
        (x) =>
          `${RES[x.result].e} ${mem(x.member_id).name} · ${state.goals.find((g) => g.member_id === x.member_id).title}${x.comment ? ` — ${x.comment}` : ""}`,
      );
      state.retro = null;
      await loadAll();
      render();
      sheetShare(`🍽️ ${MONTH_LABEL} 회고`, lines.join("\n"));
    });
  },
};
function saveComment() {
  const g = state.goals[state.retro.idx];
  const r = state.retro.results[g.member_id];
  if (r) r.comment = $("#rcomment").value;
}

// 진행률: 끌 때는 화면만, 손 뗄 때 저장. 메모: 입력 끝나면 저장.
document.addEventListener("input", (e) => {
  if (e.target.dataset.act !== "prog") return;
  const card = e.target.closest(".goal");
  card.querySelector(".bar i").style.width = e.target.value + "%";
  card.querySelector(".goal-foot span").textContent = e.target.value + "%";
});
document.addEventListener("change", (e) => {
  const el = e.target,
    id = Number(el.dataset.id);
  if (el.dataset.act === "prog")
    mutate(() =>
      api("PATCH", `/api/goals/${id}`, { progress: Number(el.value) }),
    );
  if (el.dataset.act === "memo")
    mutate(() => api("PATCH", `/api/goals/${id}`, { memo: el.value }));
});
document.addEventListener("keydown", (e) => {
  if (e.key === "Escape" && $(".scrim[data-act]")) closeSheet();
  if (e.key === "Enter" && e.target.id === "reqItem")
    $('[data-act="submit-req"]')?.click();
  if (e.key === "Enter" && e.target.id === "tokenIn")
    $('[data-act="save-token"]')?.click();
});

boot();
