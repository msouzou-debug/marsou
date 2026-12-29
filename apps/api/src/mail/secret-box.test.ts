import { describe, expect, it } from "vitest";
import { SecretBox, SecretUnreadable } from "./secret-box";

const KEY_A = "test-session-secret-a-0123456789";
const KEY_B = "test-session-secret-b-0123456789";
const SECRET = "dummy-secret-value";

describe("ADR-0041 — the client secret's envelope", () => {
  it("opens what it sealed, and never holds the text", () => {
    const box = new SecretBox(KEY_A);
    const envelope = box.seal(SECRET);
    expect(envelope).toMatch(/^v1(\.[A-Za-z0-9_-]+){3}$/);
    expect(envelope).not.toContain(SECRET);
    expect(Buffer.from(envelope.split(".")[3], "base64url").toString("latin1")).not.toContain(SECRET);
    expect(box.open(envelope)).toBe(SECRET);
    // A second process with the same SESSION_SECRET opens it too.
    expect(new SecretBox(KEY_A).open(envelope)).toBe(SECRET);
  });

  it("uses a new IV every time, so the same secret never seals the same way twice", () => {
    const box = new SecretBox(KEY_A);
    const envelopes = new Set(Array.from({ length: 50 }, () => box.seal(SECRET)));
    const ivs = new Set([...envelopes].map((e) => e.split(".")[1]));
    expect(envelopes.size).toBe(50);
    expect(ivs.size).toBe(50);
  });

  it("does not open with another SESSION_SECRET, after a change, or from another version", () => {
    const box = new SecretBox(KEY_A);
    const envelope = box.seal(SECRET);
    expect(() => new SecretBox(KEY_B).open(envelope)).toThrow(SecretUnreadable);
    const [version, iv, tag, sealed] = envelope.split(".");
    const flipped = (part: string) => {
      const bytes = Buffer.from(part, "base64url");
      bytes[0] ^= 1;
      return bytes.toString("base64url");
    };
    for (const broken of [
      [version, flipped(iv), tag, sealed],
      [version, iv, flipped(tag), sealed],
      [version, iv, tag, flipped(sealed)],
      ["v2", iv, tag, sealed],
      [version, iv, tag.slice(0, 8), sealed],
      [version, iv, tag],
      ["plain text"],
    ]) {
      expect(() => box.open(broken.join("."))).toThrow(SecretUnreadable);
    }
  });

  it("says nothing about the value when it does not open", () => {
    try {
      new SecretBox(KEY_B).open(new SecretBox(KEY_A).seal(SECRET));
      expect.unreachable();
    } catch (error) {
      expect(String(error)).not.toContain(SECRET);
    }
  });
});
