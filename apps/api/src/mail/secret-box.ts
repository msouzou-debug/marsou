/**
 * ADR-0041 — the envelope the Microsoft 365 client secret is stored in.
 *
 *   v1.<iv>.<tag>.<ciphertext>     each part base64url
 *
 * AES-256-GCM with a random 96-bit IV per write. The key is not a setting of
 * its own: it is derived with HKDF-SHA256 from the server's SESSION_SECRET
 * under a fixed label, so it is a different key from the one the session
 * tokens are signed with and there is nothing new to place on the server. The
 * column's name is authenticated with the text, so an envelope copied into
 * some other column, or some other envelope copied into this one, does not
 * open.
 *
 * What it protects against and what it does not is in ADR-0041: a copy of the
 * database alone does not give the secret away; the database and api.env
 * together do.
 *
 * RULE: nothing here logs, and no error it throws carries a value.
 */
import { createCipheriv, createDecipheriv, hkdfSync, randomBytes } from "node:crypto";

const VERSION = "v1";
const IV_BYTES = 12;
const TAG_BYTES = 16;
const KEY_LABEL = "ecapital/mail-connection/client-secret/v1";
const AAD = Buffer.from("ecapital.mail_connection.secret_encrypted/v1", "utf8");

/** The stored envelope does not open with this server's key. */
export class SecretUnreadable extends Error {
  constructor() {
    super("the stored client secret does not open with this server's SESSION_SECRET");
  }
}

export class SecretBox {
  private readonly key: Buffer;

  constructor(sessionSecret: string) {
    this.key = Buffer.from(hkdfSync("sha256", sessionSecret, Buffer.alloc(0), KEY_LABEL, 32));
  }

  seal(secret: string): string {
    const iv = randomBytes(IV_BYTES);
    const cipher = createCipheriv("aes-256-gcm", this.key, iv, { authTagLength: TAG_BYTES });
    cipher.setAAD(AAD);
    const sealed = Buffer.concat([cipher.update(secret, "utf8"), cipher.final()]);
    return [VERSION, ...[iv, cipher.getAuthTag(), sealed].map((part) => part.toString("base64url"))].join(".");
  }

  open(envelope: string): string {
    const parts = envelope.split(".");
    if (parts.length !== 4 || parts[0] !== VERSION) throw new SecretUnreadable();
    const [iv, tag, sealed] = parts.slice(1).map((part) => Buffer.from(part, "base64url"));
    if (iv.length !== IV_BYTES || tag.length !== TAG_BYTES) throw new SecretUnreadable();
    try {
      const decipher = createDecipheriv("aes-256-gcm", this.key, iv, { authTagLength: TAG_BYTES });
      decipher.setAAD(AAD);
      decipher.setAuthTag(tag);
      return Buffer.concat([decipher.update(sealed), decipher.final()]).toString("utf8");
    } catch {
      throw new SecretUnreadable();
    }
  }
}
