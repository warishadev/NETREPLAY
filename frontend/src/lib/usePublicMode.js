import { useEffect, useState } from "react";
import { getServerInfo } from "../api/client.js";

// true on the public server, where each visitor sees the demos plus their own work.
export function usePublicMode() {
  const [pub, setPub] = useState(false);
  useEffect(() => {
    let alive = true;
    getServerInfo().then((info) => alive && setPub(!!info?.public));
    return () => { alive = false; };
  }, []);
  return pub;
}
