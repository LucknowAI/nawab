import { describe, it, expect, vi, beforeEach, afterEach } from "vitest";
import { useEffect } from "react";
import { render, act, waitFor, cleanup } from "@testing-library/react";
import { useNawabWS } from "../useNawabWS";
import { BackendStatusProvider } from "../../context/BackendStatusContext";

/** Auth-failure / reconnect behaviour: no endless loop, no stuck composer, no run before auth. */

const sent: string[] = [];
let sockets: FakeWebSocket[] = [];
let releaseToken: () => void;

class FakeWebSocket {
  static OPEN = 1;
  readyState = 1;
  onopen: (() => void) | null = null;
  onmessage: ((e: { data: string }) => void) | null = null;
  onerror: (() => void) | null = null;
  onclose: ((e: { code: number }) => void) | null = null;
  constructor() {
    sockets.push(this);
    setTimeout(() => this.onopen?.(), 0);
  }
  send(data: string) { sent.push(data); }
  close() {}
}

const seen = { api: null as ReturnType<typeof useNawabWS> | null };
const api = () => seen.api!;

function Probe() {
  const value = useNawabWS({ threadId: "thread-1", isExistingThread: false });
  useEffect(() => { seen.api = value; });
  return null;
}

const mount = () =>
  render(<BackendStatusProvider><Probe /></BackendStatusProvider>);

describe("useNawabWS — auth failure and reconnect", () => {
  beforeEach(() => {
    sent.length = 0;
    sockets = [];
    vi.stubGlobal("WebSocket", FakeWebSocket);
    global.fetch = vi.fn().mockResolvedValue({
      ok: true,
      json: async () => ({ token: "t" }),
    } as Response);
  });
  afterEach(() => {
    cleanup();
    vi.unstubAllGlobals();
    vi.restoreAllMocks();
  });

  it("does not reconnect after the server refuses with 4001", async () => {
    mount();
    await waitFor(() => expect(sent.length).toBe(1));
    act(() => sockets[0].onclose?.({ code: 4001 }));
    await new Promise(r => setTimeout(r, 1200)); // longer than the first backoff delay
    expect(sockets.length).toBe(1);
    expect(api().items.some(i => i.kind === "text" && i.text.includes("log in again"))).toBe(true);
  });

  it("retries, not \"log in again\", when the ticket service is down", async () => {
    global.fetch = vi.fn().mockResolvedValue({ ok: false, status: 502 } as Response);
    mount();
    await waitFor(() => expect(sockets.length).toBe(1));
    await act(async () => { await new Promise(r => setTimeout(r, 10)); });
    act(() => sockets[0].onclose?.({ code: 4001 }));
    await waitFor(() => expect(sockets.length).toBe(2), { timeout: 2000 });
    expect(api().items.some(i => i.kind === "text" && i.text.includes("log in again"))).toBe(false);
  });

  it("ignores a late ticket for a socket that was already replaced", async () => {
    const gate = new Promise<void>(r => { releaseToken = r; });
    global.fetch = vi.fn().mockImplementationOnce(async () => {
      await gate;
      return { ok: true, json: async () => ({ token: "old" }) } as Response;
    }).mockImplementation(() => new Promise(() => {}));
    mount();
    await waitFor(() => expect(sockets.length).toBe(1));
    await act(async () => { await new Promise(r => setTimeout(r, 10)); });
    act(() => sockets[0].onclose?.({ code: 1006 }));
    await waitFor(() => expect(sockets.length).toBe(2), { timeout: 2000 });
    await act(async () => { releaseToken(); });
    let ok = true;
    act(() => { ok = api().sendMessage("hi"); });
    expect(ok).toBe(false);
  });

  it("unlocks the composer when the socket drops mid-run", async () => {
    mount();
    await waitFor(() => expect(sent.length).toBe(1));
    act(() => { api().sendMessage("hi"); });
    expect(api().running).toBe(true);
    act(() => sockets[0].onclose?.({ code: 1006 }));
    await waitFor(() => expect(api().running).toBe(false));
  });

  it("stops waiting for an answer when the socket drops during a question", async () => {
    mount();
    await waitFor(() => expect(sent.length).toBe(1));
    act(() => { api().sendMessage("hi"); });
    act(() => sockets[0].onmessage?.({ data: JSON.stringify({ type: "question", question: "Which city?" }) }));
    await waitFor(() => expect(api().awaitingQuestion).toBe(true));
    act(() => sockets[0].onclose?.({ code: 1006 }));
    await waitFor(() => expect(api().awaitingQuestion).toBe(false));
  });

  it("refuses to send `run` until the auth frame has gone out", async () => {
    const gate = new Promise<void>(r => { releaseToken = r; });
    global.fetch = vi.fn().mockImplementation(async () => {
      await gate;
      return { ok: true, json: async () => ({ token: "t" }) } as Response;
    });
    mount();
    await waitFor(() => expect(sockets.length).toBe(1));
    await act(async () => { await new Promise(r => setTimeout(r, 10)); }); // socket open, ticket pending
    let ok = true;
    act(() => { ok = api().sendMessage("hi"); });
    expect(ok).toBe(false);
    expect(sent.length).toBe(0);
    await act(async () => { releaseToken(); });
    await waitFor(() => expect(JSON.parse(sent[0]).type).toBe("auth"));
    act(() => { ok = api().sendMessage("hi"); });
    expect(ok).toBe(true);
  });
});
