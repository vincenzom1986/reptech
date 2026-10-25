import type { ConnectionManage } from "@/lib/connections";

/** One management panel open at a time: same card closes it, another card switches to it. */
export function toggleOpen(current: ConnectionManage | null, clicked: ConnectionManage): ConnectionManage | null {
  return current === clicked ? null : clicked;
}
