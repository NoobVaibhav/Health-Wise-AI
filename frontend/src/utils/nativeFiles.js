// The Android (and later iOS) app's way of saving and sharing a file. A WebView ignores <a download> and has no print dialog, so the file is written to the app's cache folder and handed to the
// system share sheet, where the person can save it to Files or Drive, send it, or open it in another app. Nothing here needs a storage permission. Registered once at start-up (main.jsx).
import { Directory, Filesystem } from "@capacitor/filesystem";
import { Share } from "@capacitor/share";

const toBase64 = (blob) => new Promise((resolve, reject) => {
  const reader = new FileReader();
  reader.onload = () => resolve(String(reader.result).split(",")[1] || "");
  reader.onerror = () => reject(reader.error);
  reader.readAsDataURL(blob);
});

async function writeToCache(file) {
  const path = `healthwise/${file.name}`;
  await Filesystem.writeFile({ path, data: await toBase64(file.blob), directory: Directory.Cache, recursive: true });
  const { uri } = await Filesystem.getUri({ path, directory: Directory.Cache });
  return uri;
}

async function sendToSheet(file, dialogTitle) {
  const url = await writeToCache(file);
  try { await Share.share({ title: file.name, url, dialogTitle }); }
  catch (e) { if (!/cancel/i.test(String(e?.message || e))) throw e; }                                 // closing the sheet is not an error
}

export const nativeFileAdapter = {
  save: (file) => sendToSheet(file, "Save or send the file"),
  share: (file) => sendToSheet(file, "Share the file"),
  open: (file) => sendToSheet(file, "Open with"),
};
