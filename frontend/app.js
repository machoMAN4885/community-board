// 우리 모임 보드 프론트엔드. 서버 API(/api/...)와 통신한다.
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

const today = new Date();

// HTTP 헤더에는 영문·숫자·기호(ASCII)만 넣을 수 있음. 한글 등이 섞이면 요청 자체가 실패함
const isHeaderSafe = (s) => /^[\x21-\x7e]+$/.test(s);

const state = {
  token: isHeaderSafe(store.get("fb_token") || "") ? store.get("fb_token") : "",
  me: store.get("fb_me") || "",
  tab: "cal",
  members: [],
  pushKey: "",
  year: today.getFullYear(),
  month: today.getMonth() + 1,
  schedules: [],
  meetups: [], // 전체 (active + done)
  retros: [], // 소감이 달린 모임 묶음
};

// ---------- API ----------
class ApiError extends Error {
  constructor(status, msg) {
    super(msg);
    this.status = status;
  }
}

async function api(method, path, body) {
  let res;
  try {
    res = await fetch(path, {
      method,
      headers: {
        "Content-Type": "application/json",
        "X-Family-Token": state.token,
        "X-Member-Id": state.me,
      },
      body: body === undefined ? undefined : JSON.stringify(body),
    });
  } catch (_) {
    throw new ApiError(0, "서버에 연결하지 못했어요. 네트워크 연결을 확인해 주세요.");
  }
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
const dot = (id) => {
  const m = mem(id);
  return `<span class="dot" style="background:var(${m.color})">${esc(m.name[0])}</span>`;
};
const names = (ids) => ids.map((i) => mem(i).name).join("·");
// 받침 있으면 '이', 없으면 '가' (새열이 / 엄마가)
const iga = (name) => {
  const c = (name || "").charCodeAt((name || "").length - 1);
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
  const [schedules, meetups, retros] = await Promise.all([
    api("GET", `/api/schedules?year=${state.year}&month=${state.month}`),
    api("GET", "/api/meetups?state=all"),
    api("GET", "/api/retros"),
  ]);
  Object.assign(state, { schedules, meetups, retros });
}

async function boot() {
  if (!state.token) return renderGate();
  await run(async () => {
    const b = await api("GET", "/api/bootstrap");
    Object.assign(state, { members: b.members, pushKey: b.push_public_key });
    $("#subtitle").textContent = `모임 멤버 ${b.members.length}명`;
    if (!state.members.some((m) => m.id === state.me)) {
      state.me = "";
      renderShell();
      return sheetWho(true);
    }
    await loadAll();
    renderShell();
  });
}

// 다른 멤버가 바꾼 내용을 반영: 화면으로 돌아올 때 + 30초마다
document.addEventListener("visibilitychange", () => {
  if (!document.hidden && state.me && !$("#layer").innerHTML) refresh();
});
setInterval(() => {
  if (!document.hidden && state.me && !$("#layer").innerHTML) refresh();
}, 30000);
async function refresh() {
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
      <h2>모임 비밀번호가 필요해요</h2>
      <p class="note" style="margin-top:0">단톡방에 올라온 링크로 들어오면 자동으로 입력돼요.</p>
      <label class="lbl" for="tokenIn" style="display:block;font-size:14px;color:var(--ink2);margin:16px 0 8px">모임 비밀번호</label>
      <input class="field" id="tokenIn" inputmode="text" autocomplete="off">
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
    state.tab === "cal" ? viewCal() : state.tab === "meet" ? viewMeet() : viewRetro();
}

// ----- 캘린더 -----
function monthLabel() {
  return `${state.year}년 ${state.month}월`;
}
function viewCal() {
  const byDate = {};
  for (const s of state.schedules) {
    (byDate[s.date] ||= []).push(s);
  }
  const dates = Object.keys(byDate).sort();
  return `
  <div class="dday">
    <button class="btn btn-ghost btn-sm" type="button" data-act="cal-prev">‹ 이전 달</button>
    <div style="text-align:center"><div class="v">${monthLabel()}</div></div>
    <button class="btn btn-ghost btn-sm" type="button" data-act="cal-next">다음 달 ›</button>
  </div>
  <div class="section-hd"><h2>이번 달 일정 ${state.schedules.length}개</h2></div>
  ${
    dates.length
      ? dates
          .map(
            (d) => `<div class="loc"><div class="loc-name">${d.slice(5).replace("-", "/")}</div>${byDate[d].map(scheduleRow).join("")}</div>`,
          )
          .join("")
      : `<div class="empty">이번 달 일정이 없어요. 아래 버튼으로 추가해 보세요.</div>`
  }
  <button class="btn btn-primary btn-add" type="button" data-act="add-sched">일정 추가</button>`;
}

function scheduleRow(s) {
  const who = s.member_id ? `${dot(s.member_id)}${esc(mem(s.member_id).name)}` : "모두";
  const meetupTag = s.meetup_id ? `<span class="tag want">모이자</span>` : "";
  const del =
    s.created_by === state.me && !s.meetup_id
      ? `<button class="btn btn-ghost btn-sm" type="button" data-act="del-sched" data-id="${s.id}">지우기</button>`
      : "";
  return `<div class="item"><div class="item-main"><div class="item-title">${esc(s.title)} ${meetupTag}</div><div class="item-meta">${s.time ? s.time + " · " : ""}${who}</div></div>${del}</div>`;
}

// ----- 모이자 -----
function viewMeet() {
  const active = state.meetups.filter((m) => m.status !== "done");
  return `
  <div class="section-hd"><h2>모이자 ${active.length}개</h2></div>
  ${
    active.length
      ? active.map(meetCard).join("")
      : `<div class="empty">아직 모이자는 없어요. 먼저 제안해 보세요.</div>`
  }
  <button class="btn btn-primary btn-add" type="button" data-act="add-meet">모이자 제안하기</button>`;
}

function meetCard(m) {
  const mine = m.proposer_id === state.me;
  const joined = m.joined.includes(state.me);
  const confirmed = m.status === "confirmed";
  let actions = "";
  if (confirmed) {
    actions = mine
      ? `<button class="btn btn-primary btn-sm" type="button" data-act="retro-start" data-id="${m.id}">소감 남기러 가기</button>`
      : `<span class="item-meta">확정 · ${m.proposed_date}</span>`;
  } else {
    actions = `
      ${mine ? `<button class="btn btn-primary btn-sm" type="button" data-act="confirm-meet" data-id="${m.id}">날짜 확정</button>` : `<button class="cheer" type="button" data-act="join-meet" data-id="${m.id}" aria-pressed="${joined}">${joined ? "갈래요 ✓" : "나도 갈래요"}</button>`}
      ${mine ? `<button class="btn btn-ghost btn-sm" type="button" data-act="del-meet" data-id="${m.id}">취소</button>` : ""}`;
  }
  return `<div class="goal">
    <div class="goal-hd"><div class="goal-who">${dot(m.proposer_id)}${esc(mem(m.proposer_id).name)} 제안${confirmed ? ` <span class="goal-yearly">· 확정됨 ${esc(m.proposed_date || "")}</span>` : ""}</div></div>
    <div class="goal-title">${esc(m.title)}</div>
    ${m.memo ? `<div class="goal-memo">${esc(m.memo)}</div>` : ""}
    <div class="goal-foot"><span>${m.joined.length ? "참여: " + esc(names(m.joined)) : "아직 참여자 없음"}</span></div>
    <div class="sheet-actions" style="margin-top:14px">${actions}</div>
  </div>`;
}

// ----- 모임 소감 -----
const RES = {
  good: { l: "좋았어요", e: "🎉" },
  meh: { l: "그냥그랬어요", e: "🙂" },
  again: { l: "다음에 또", e: "🌱" },
};
function viewRetro() {
  const doneMeetups = state.meetups.filter((m) => m.status === "done");
  const retroMap = Object.fromEntries(state.retros.map((r) => [r.meetup_id, r]));
  const participants = (m) => [m.proposer_id, ...m.joined];
  const mine = (m) => (retroMap[m.id]?.entries || []).find((e) => e.member_id === state.me);
  const pending = doneMeetups.filter((m) => participants(m).includes(state.me) && !mine(m));

  return `
  ${
    pending.length
      ? `<div class="section-hd"><h2>소감 남기기</h2></div>${pending.map(retroForm).join("")}`
      : ""
  }
  <div class="section-hd"><h2>지난 모임 소감</h2></div>
  ${
    doneMeetups.length
      ? doneMeetups
          .map((m) => {
            const r = retroMap[m.id];
            const entries = r ? r.entries : [];
            return `<div class="arch"><div class="loc-name">${esc(m.title)}${m.proposed_date ? " · " + m.proposed_date : ""}</div>${
              entries.length
                ? entries
                    .map(
                      (e) =>
                        `<div class="arch-row">${dot(e.member_id)}<div style="min-width:0">${esc(mem(e.member_id).name)}<small>${esc(e.comment)}</small></div><span class="res ${e.result === "good" ? "ok" : ""}">${RES[e.result].e} ${RES[e.result].l}</span></div>`,
                    )
                    .join("")
                : `<div class="arch-row"><span class="note" style="margin:0">아직 소감이 없어요.</span></div>`
            }</div>`;
          })
          .join("")
      : `<div class="empty">끝난 모임이 없어요. 모이자를 확정하고 소감을 시작해 보세요.</div>`
  }`;
}

function retroForm(m) {
  return `<div class="retro-card" style="margin-bottom:12px">
    <div class="retro-goal" style="font-size:20px">${esc(m.title)}</div>
    <div class="result-opts">${Object.entries(RES)
      .map(
        ([k, v]) =>
          `<button class="ropt" type="button" data-act="ropt" data-id="${m.id}" data-v="${k}"><span>${v.e}</span>${v.l}</button>`,
      )
      .join("")}</div>
    <input class="field" id="rcomment-${m.id}" maxlength="120" placeholder="한 줄 코멘트 (선택)">
    <div class="sheet-actions"><button class="btn btn-primary" style="flex:1" type="button" data-act="rsave" data-id="${m.id}" disabled>저장</button></div>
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

function sheetAddSched() {
  const pad = (n) => String(n).padStart(2, "0");
  const def = `${state.year}-${pad(state.month)}-${pad(Math.min(today.getDate(), 28))}`;
  openSheet(`<h3>일정 추가</h3>
    <label class="lbl" for="sTitle">무슨 일정이에요?</label>
    <input class="field" id="sTitle" maxlength="60" placeholder="예: 스터디, 병원" autocomplete="off">
    <label class="lbl" for="sDate">날짜</label>
    <input class="field" id="sDate" type="date" value="${def}">
    <label class="lbl" for="sTime">시간 (선택)</label>
    <input class="field" id="sTime" type="time">
    <div class="sheet-actions"><button class="btn btn-ghost" type="button" data-act="close">취소</button><button class="btn btn-primary" type="button" data-act="submit-sched">저장</button></div>`);
  setTimeout(() => $("#sTitle")?.focus(), 50);
}

function sheetAddMeet() {
  openSheet(`<h3>모이자 제안하기</h3>
    <label class="lbl" for="mTitle">무슨 모임이에요?</label>
    <input class="field" id="mTitle" maxlength="60" placeholder="예: 치킨 먹자, 영화 보기" autocomplete="off">
    <label class="lbl" for="mMemo">한 줄 설명 (선택)</label>
    <input class="field" id="mMemo" maxlength="200" placeholder="예: 다음 주 주말 중에 괜찮은 사람끼리">
    <div class="sheet-actions"><button class="btn btn-ghost" type="button" data-act="close">취소</button><button class="btn btn-primary" type="button" data-act="submit-meet">제안하기</button></div>`);
  setTimeout(() => $("#mTitle")?.focus(), 50);
}

function sheetConfirmMeet(id) {
  const pad = (n) => String(n).padStart(2, "0");
  const def = `${today.getFullYear()}-${pad(today.getMonth() + 1)}-${pad(today.getDate())}`;
  openSheet(`<h3>날짜 확정</h3>
    <label class="lbl" for="cDate">언제 만나요?</label>
    <input class="field" id="cDate" type="date" value="${def}">
    <div class="sheet-actions"><button class="btn btn-ghost" type="button" data-act="close">취소</button><button class="btn btn-primary" type="button" data-act="submit-confirm" data-id="${id}">확정하기</button></div>`);
}

async function sheetLog() {
  await run(async () => {
    const evs = await api("GET", "/api/events?limit=40");
    openSheet(`<h3>이벤트 로그</h3>
      <p class="note" style="margin-top:-6px">멤버가 한 일과 알림이 누구에게 갔는지 보여줘요.</p>
      ${
        evs.length
          ? evs
              .map(
                (
                  e,
                ) => `<div class="ev"><div class="ev-hd"><code>${esc(e.name)}</code><time>${ago(e.created_at)}</time></div>
        <div>${esc(mem(e.actor_id).name)} · ${esc(e.payload.title || "")}</div>
        <div class="ev-to">알림 → ${e.recipients.length ? `<b>${esc(names(e.recipients))}</b>${e.delivered_at ? "" : " (보내는 중)"}` : "없음 (기록만)"}</div></div>`,
              )
              .join("")
          : `<div class="empty" style="margin-top:10px">아직 이벤트가 없어요.</div>`
      }
      <div class="sheet-actions"><button class="btn btn-ghost" style="flex:1" type="button" data-act="close">닫기</button></div>`);
  });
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
    if (!isHeaderSafe(t))
      return renderGate("비밀번호는 영문과 숫자로 되어 있어요. 단톡방 링크로 들어오거나 다시 확인해 주세요.");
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

  // ----- 캘린더 -----
  "cal-prev": () => {
    state.month--;
    if (state.month < 1) {
      state.month = 12;
      state.year--;
    }
    mutate(() => Promise.resolve());
  },
  "cal-next": () => {
    state.month++;
    if (state.month > 12) {
      state.month = 1;
      state.year++;
    }
    mutate(() => Promise.resolve());
  },
  "add-sched": sheetAddSched,
  "submit-sched": async (el) => {
    const title = $("#sTitle").value.trim();
    const date = $("#sDate").value;
    if (!title || !date) return $("#sTitle").focus();
    el.disabled = true;
    await mutate(() =>
      api("POST", "/api/schedules", {
        title,
        date,
        time: $("#sTime").value || null,
      }),
    );
    closeSheet();
  },
  "del-sched": (el, id) => mutate(() => api("DELETE", `/api/schedules/${id}`)),

  // ----- 모이자 -----
  "add-meet": sheetAddMeet,
  "submit-meet": async (el) => {
    const title = $("#mTitle").value.trim();
    if (!title) return $("#mTitle").focus();
    el.disabled = true;
    await mutate(() =>
      api("POST", "/api/meetups", { title, memo: $("#mMemo").value.trim() }),
    );
    closeSheet();
  },
  "join-meet": (el, id) => mutate(() => api("POST", `/api/meetups/${id}/join`)),
  "confirm-meet": (el, id) => sheetConfirmMeet(id),
  "submit-confirm": async (el, _id) => {
    const id = Number(el.dataset.id);
    const date = $("#cDate").value;
    if (!date) return;
    el.disabled = true;
    await mutate(() =>
      api("POST", `/api/meetups/${id}/confirm`, { proposed_date: date }),
    );
    closeSheet();
  },
  "del-meet": (el, id) => {
    if (el.dataset.armed) return mutate(() => api("DELETE", `/api/meetups/${id}`));
    el.dataset.armed = "1";
    el.textContent = "정말 취소";
    setTimeout(() => {
      if (el.isConnected) {
        delete el.dataset.armed;
        el.textContent = "취소";
      }
    }, 3000);
  },
  "retro-start": (el, id) =>
    mutate(async () => {
      await api("POST", `/api/retros/${id}/start`);
      state.tab = "retro";
    }),

  // ----- 모임 소감 -----
  ropt: (el, _id) => {
    const id = Number(el.dataset.id);
    el.parentElement
      .querySelectorAll(".ropt")
      .forEach((b) => b.removeAttribute("aria-pressed"));
    el.setAttribute("aria-pressed", "true");
    el.closest(".retro-card").dataset.result = el.dataset.v;
    el.closest(".retro-card").querySelector('[data-act="rsave"]').disabled = false;
  },
  rsave: async (el, id) => {
    const result = el.closest(".retro-card").dataset.result;
    const comment = $(`#rcomment-${id}`).value.trim();
    if (!result) return;
    el.disabled = true;
    await mutate(() => api("POST", `/api/retros/${id}`, { result, comment }));
  },
};

document.addEventListener("keydown", (e) => {
  if (e.key === "Escape" && $(".scrim[data-act]")) closeSheet();
  if (e.key === "Enter" && e.target.id === "tokenIn")
    $('[data-act="save-token"]')?.click();
});

boot();
