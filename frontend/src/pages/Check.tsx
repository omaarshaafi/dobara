import { useState, type DragEvent, type FormEvent } from "react";
import { useNavigate } from "react-router";
import { api, mine } from "../api";
import { Samples } from "../components/Samples";
import { Icon, Notice, useSlow, useTitle } from "../ui";

const MAX_MB = 10;
const TYPES = ".pdf,.txt,.png,.jpg,.jpeg,.webp";

interface Doc { file: File | null; text: string; paste: boolean; error: string | null }
const EMPTY: Doc = { file: null, text: "", paste: false, error: null };

function DocInput({ name, tone, title, help, doc, onChange }: {
  name: string; tone: "letter" | "policy"; title: string; help: string; doc: Doc; onChange: (d: Doc) => void;
}) {
  const [over, setOver] = useState(false);
  const pick = (file: File | undefined) => {
    if (!file) return;
    if (file.size > MAX_MB * 1024 * 1024) return onChange({ ...doc, file: null, error: `This file is larger than ${MAX_MB} MB. Try a smaller PDF, or paste the text.` });
    if (!/\.(pdf|txt|png|jpe?g|webp)$/i.test(file.name)) return onChange({ ...doc, file: null, error: "Use a PDF, a photo or a text file." });
    onChange({ ...doc, file, error: null });
  };
  const drop = (e: DragEvent) => {
    e.preventDefault();
    setOver(false);
    pick(e.dataTransfer.files[0]);
  };
  return (
    <fieldset className={`slip-${tone} p-5 sm:p-6`}>
      <legend className="sr-only">{title}</legend>
      <h2 className="text-2xl">{title}</h2>
      <p className="mt-1">{help}</p>
      {doc.paste ? (
        <>
          <label htmlFor={`${name}-text`} className="mt-4 block font-semibold">Text of the {tone}</label>
          <textarea id={`${name}-text`} className="field mt-1 h-48 font-serif" value={doc.text} maxLength={400000}
            onChange={(e) => onChange({ ...doc, text: e.target.value, error: null })} />
        </>
      ) : doc.file ? (
        <div className="mt-4 flex items-center gap-3 bg-paper p-4">
          <Icon name="file" className="size-6" />
          <p className="min-w-0 grow truncate font-medium">{doc.file.name}</p>
          <button type="button" className="link" onClick={() => onChange({ ...doc, file: null })}>Remove</button>
        </div>
      ) : (
        <label htmlFor={name} onDragOver={(e) => { e.preventDefault(); setOver(true); }} onDragLeave={() => setOver(false)} onDrop={drop}
          className={`mt-4 flex min-h-32 flex-col items-center justify-center gap-1 border-2 border-dashed border-ink p-4 text-center focus-within:outline-3 focus-within:outline-offset-2 focus-within:outline-action ${over ? "bg-white" : "bg-white/60 hover:bg-white"}`}>
          <Icon name="upload" className="size-7" />
          <span className="font-semibold">Choose a file or drop it here</span>
          <span className="text-[0.9375rem]">PDF, photo or text, up to {MAX_MB} MB</span>
          <input id={name} type="file" accept={TYPES} className="sr-only" onChange={(e) => pick(e.target.files?.[0])} />
        </label>
      )}
      {doc.error && <p role="alert" className="mt-3 flex gap-2 font-semibold"><Icon name="alert" />{doc.error}</p>}
      <button type="button" className="mt-3 min-h-8 font-semibold underline underline-offset-4" onClick={() => onChange({ ...doc, paste: !doc.paste, error: null })}>
        {doc.paste ? "Upload a file instead" : "Paste the text instead"}
      </button>
    </fieldset>
  );
}

const filled = (d: Doc) => (d.paste ? d.text.trim().length > 0 : d.file !== null);

export function Check() {
  useTitle("Check a claim");
  const [letter, setLetter] = useState(EMPTY);
  const [policy, setPolicy] = useState(EMPTY);
  const [sending, setSending] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const slow = useSlow(sending);
  const navigate = useNavigate();

  const submit = async (e: FormEvent) => {
    e.preventDefault();
    if (!filled(letter)) return setLetter({ ...letter, error: "Add the rejection letter to start." });
    const form = new FormData();
    for (const [name, doc] of [["letter", letter], ["policy", policy]] as const) {
      if (!filled(doc)) continue;
      if (doc.paste) form.append(`${name}_text`, doc.text);
      else form.append(name, doc.file!);
    }
    setSending(true);
    setError(null);
    try {
      const { id } = await api.create(form);
      mine.add(id);
      navigate(`/case/${id}`);
    } catch (err) {
      setError((err as Error).message);
      setSending(false);
    }
  };

  return (
    <div className="mx-auto max-w-7xl px-4 pt-8 sm:px-8">
      <h1 className="text-5xl">Check a claim</h1>
      <form onSubmit={submit} noValidate className="mt-7">
        <div className="grid gap-5 md:grid-cols-2">
          <DocInput name="letter" tone="letter" title="Rejection letter" doc={letter} onChange={setLetter}
            help="The letter or email that refuses your claim, or pays only part of it." />
          <DocInput name="policy" tone="policy" title="Policy wording" doc={policy} onChange={setPolicy}
            help="The full booklet with numbered clauses. You can go on without it, but we can check far less." />
        </div>
        <div className="mt-6 flex flex-wrap items-center gap-x-6 gap-y-3">
          <button type="submit" className="btn btn-main min-h-13 px-6 text-xl" disabled={sending}>{sending ? "Sending your files" : "Check this claim"}</button>
          <p className="max-w-xl text-soft">
            Your files are deleted after 24 hours, or when you delete the case. Anyone with the case link can open it, so share it with care.
          </p>
        </div>
        {slow && <p className="mt-4 font-medium">The server is waking up. This can take about a minute. Keep this page open.</p>}
        {error && <div className="mt-5"><Notice tone="bad">{error}</Notice></div>}
      </form>
      <section className="mt-16 max-w-3xl">
        <h2 className="mb-4 text-3xl">Or try a sample letter</h2>
        <Samples />
        <p className="mt-4">
          To try the upload yourself, download a <a className="link" href="/api/samples/wrong_clause.pdf">sample letter</a> and
          the <a className="link" href="/api/samples/policy.pdf">sample policy</a>.
        </p>
      </section>
    </div>
  );
}
