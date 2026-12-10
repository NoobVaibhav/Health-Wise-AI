// A button that opens, saves or prints a file: { run, retry, busy, error }. While it works the button shows it is busy, a failure always becomes one clear message (never silence),
// and retry() repeats the same call. The cancelled case (the person closed the viewer or the share sheet) is not an error.
import { useCallback, useRef, useState } from "react";
import { useToast } from "../components/Toast";
import { describeFileError } from "../utils/fileActions";

export default function useFileAction(action) {
  const toast = useToast();
  const [state, setState] = useState({ busy: false, error: "" });
  const latest = useRef(action);
  latest.current = action;
  const args = useRef([]);
  const alive = useRef(true);

  const run = useCallback(async (...a) => {
    args.current = a;
    setState({ busy: true, error: "" });
    try {
      const result = await latest.current(...a);
      setState({ busy: false, error: "" });
      return result;
    } catch (e) {
      if (e?.code === "cancelled") { setState({ busy: false, error: "" }); return undefined; }
      const message = await describeFileError(e);
      setState({ busy: false, error: message });
      toast(message, "error");
      return undefined;
    }
  }, [toast]);

  const retry = useCallback(() => run(...args.current), [run]);
  const clear = useCallback(() => setState({ busy: false, error: "" }), []);
  void alive;
  return { run, retry, clear, busy: state.busy, error: state.error };
}
