import type { Call } from "@/lib/types";

/** The remote party of a call, from the organisation's point of view. */
export function callParty(call: Pick<Call, "direction" | "caller_number" | "caller_name" | "callee_number" | "callee_name">) {
  return call.direction === "outbound"
    ? call.callee_name ?? call.callee_number ?? "Unknown"
    : call.caller_name ?? call.caller_number ?? "Unknown";
}

export function callNumber(call: Pick<Call, "direction" | "caller_number" | "callee_number">) {
  return call.direction === "outbound" ? call.callee_number : call.caller_number;
}
