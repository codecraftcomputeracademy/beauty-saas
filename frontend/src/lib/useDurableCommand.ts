import { useRef, useState } from "react";
import { apiRequest, ApiRequestError } from "./api";

type PendingCommand = { path: string; body: Record<string, unknown>; label: string };
export function useDurableCommand(token: string, identity: string, domain: "financial" | "inventory", endpoint: string) {
  const storageKey = "salon." + domain + ".pending." + identity;
  const read = (): PendingCommand | null => {
    const value = sessionStorage.getItem(storageKey);
    return value ? JSON.parse(value) as PendingCommand : null;
  };
  const [pending, setPending] = useState<PendingCommand | null>(read);
  const inFlight = useRef(false);

  async function send<T>(command: PendingCommand, retrying = false): Promise<T> {
    if (inFlight.current) throw new Error("A request is already running.");
    inFlight.current = true;
    try {
      // Persist before sending. Storage failure must prevent an unprotected write.
      sessionStorage.setItem(storageKey, JSON.stringify(command));
      setPending(command);
      const result = await apiRequest<T>(command.path, {token, method:"POST", body:command.body});
      sessionStorage.removeItem(storageKey);
      setPending(null);
      return result;
    } catch (error) {
      // A rejection of the first attempt is safe to edit. An uncertain retry stays frozen until status is checked.
      if (error instanceof ApiRequestError && !retrying && [400,403,404,409,422].includes(error.status)) {
        sessionStorage.removeItem(storageKey);
        setPending(null);
      }
      throw error;
    } finally {
      inFlight.current = false;
    }
  }
  async function execute<T>(path: string, body: Record<string, unknown>, label: string): Promise<T> {
    if (read()) throw new Error("Resolve the pending request before starting another.");
    return send<T>({path, body:{...body,idempotency_key:crypto.randomUUID()}, label});
  }
  async function retry<T>(): Promise<{ command: PendingCommand; result: T }> {
    const command = read();
    if (!command) throw new Error("There is no pending transaction.");
    const status = await apiRequest<{status:string;response?:T}>(`${endpoint}/${command.body.idempotency_key}`, {token});
    if (status.status === "COMMITTED") {
      sessionStorage.removeItem(storageKey); setPending(null);
      return {command, result: status.response as T};
    }
    return {command, result: await send<T>(command)};
  }
  return {pending,execute,retry};
}
