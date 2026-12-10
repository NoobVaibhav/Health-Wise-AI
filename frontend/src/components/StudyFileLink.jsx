// A scan file of a radiology study as a link that opens it in the in-app viewer (never in a popup).
import { fetchStudyFile } from "../services/diagnosticsApi";
import { useFileViewer } from "../context/FileViewerContext";

export default function StudyFileLink({ file }) {
  const viewer = useFileViewer();
  return (
    <button type="button" className="min-h-11 text-left font-semibold text-brand-700 underline" onClick={() => viewer.open((opts) => fetchStudyFile(file.id, { ...opts, fallbackName: file.filename }), { title: file.filename })}>
      {file.filename}
    </button>
  );
}
