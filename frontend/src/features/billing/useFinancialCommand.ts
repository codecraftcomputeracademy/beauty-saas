import { useDurableCommand } from "../../lib/useDurableCommand";

export function useFinancialCommand(token: string, identity: string) {
  return useDurableCommand(token, identity, "financial", "/billing/commands");
}
