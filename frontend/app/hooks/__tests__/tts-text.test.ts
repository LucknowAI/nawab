import { describe, it, expect } from "vitest";
import { cleanForSpeech, pullTtsUtterances } from "../useNawabWS";

describe("pullTtsUtterances", () => {
  it("does not split decimals or URLs, even when the chunk ends right after the dot", () => {
    expect(pullTtsUtterances("Price is 3.").utterances).toEqual([]);
    expect(pullTtsUtterances("Price is 3.5 rupees. Done").utterances).toEqual(["Price is 3.5 rupees."]);
    expect(pullTtsUtterances("Visit www.example.com now. ").utterances).toEqual(["Visit www.example.com now."]);
  });
  it("splits on sentence ends and the Devanagari danda", () => {
    expect(pullTtsUtterances("नमस्ते। मैं नवाब हूँ। ").utterances).toEqual(["नमस्ते।", "मैं नवाब हूँ।"]);
    expect(pullTtsUtterances("Hi there! How? ok").utterances).toEqual(["Hi there!", "How?"]);
  });
});

describe("cleanForSpeech", () => {
  it("keeps underscores inside words but strips markdown", () => {
    expect(cleanForSpeech("Gomti_Nagar")).toBe("Gomti_Nagar");
    expect(cleanForSpeech("**bold** _it_ `code` [link](http://x)")).toBe("bold it code link");
  });
});
