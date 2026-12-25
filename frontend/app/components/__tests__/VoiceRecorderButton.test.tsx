import { describe, it, expect, vi, beforeEach, afterEach } from "vitest";
import { render, screen, fireEvent, waitFor, cleanup } from "@testing-library/react";
import VoiceRecorderButton from "../VoiceRecorderButton";

const stopTrack = vi.fn();
const props = {
  color: "#000",
  onTranscriptionStart: vi.fn(),
  onTranscriptionComplete: vi.fn(),
  onVoiceStateChange: vi.fn(),
};

function mockMic() {
  Object.defineProperty(navigator, "mediaDevices", {
    configurable: true,
    value: { getUserMedia: vi.fn().mockResolvedValue({ getTracks: () => [{ stop: stopTrack }] }) },
  });
}

describe("VoiceRecorderButton", () => {
  beforeEach(() => {
    stopTrack.mockClear();
    vi.spyOn(console, "error").mockImplementation(() => {});
  });
  afterEach(() => {
    cleanup();
    vi.unstubAllGlobals();
    vi.restoreAllMocks();
  });

  it("has an accessible name and pressed state", () => {
    render(<VoiceRecorderButton {...props} />);
    const btn = screen.getByRole("button", { name: "Ask by speaking" });
    expect(btn.getAttribute("aria-pressed")).toBe("false");
  });

  it("releases the mic and tells the user when MediaRecorder cannot be created", async () => {
    mockMic();
    class Broken {
      static isTypeSupported() { return false; }
      constructor() { throw new Error("NotSupportedError"); }
    }
    vi.stubGlobal("MediaRecorder", Broken);
    render(<VoiceRecorderButton {...props} />);
    fireEvent.click(screen.getByRole("button"));
    await waitFor(() => expect(screen.getByRole("status").textContent).toMatch(/Couldn't start recording/));
    expect(stopTrack).toHaveBeenCalled();
  });

  it("shows a message (not an alert) when mic permission is denied", async () => {
    Object.defineProperty(navigator, "mediaDevices", {
      configurable: true,
      value: { getUserMedia: vi.fn().mockRejectedValue(Object.assign(new Error("x"), { name: "NotAllowedError" })) },
    });
    const alertSpy = vi.fn();
    vi.stubGlobal("alert", alertSpy);
    render(<VoiceRecorderButton {...props} />);
    fireEvent.click(screen.getByRole("button"));
    await waitFor(() => expect(screen.getByRole("status").textContent).toMatch(/permission denied/));
    expect(alertSpy).not.toHaveBeenCalled();
  });
});
