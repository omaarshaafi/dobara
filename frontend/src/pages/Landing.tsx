import { Link } from "react-router";
import { Samples, useStartSample } from "../components/Samples";
import { useTitle } from "../ui";

function HeroLetter() {
  const { busy, start } = useStartSample();
  return (
    <div className="mx-auto w-full max-w-[35rem] lg:mr-0">
      <div className="relative">
      {/* The lower copies of the form, showing at the edges. */}
      <div className="absolute inset-0 translate-x-3 translate-y-3 bg-rule sm:translate-x-5 sm:translate-y-5" aria-hidden="true" />
      <div className="absolute inset-0 translate-x-1.5 translate-y-1.5 bg-policy sm:translate-x-2.5 sm:translate-y-2.5" aria-hidden="true" />
      <article className="relative bg-paper px-5 pt-6 pb-7 font-serif text-[1rem] leading-relaxed ring-1 ring-line sm:px-9 sm:pt-8" aria-label="Sample rejection letter with Dobara's notes">
        <div className="flex items-start justify-between gap-4">
          <p className="text-[0.9375rem]">Kalpanik General Insurance<br />Claims Department, Hyderabad</p>
          <p className="stamp mt-1 shrink-0 rounded-sm border-[3px] border-letter-deep px-2.5 py-0.5 font-sans text-xl font-bold text-letter-deep">Repudiated</p>
        </div>
        <p className="mt-5">Dear Sir,</p>
        <p className="mt-3">
          On scrutiny it is observed that cataract surgery is a listed procedure with a waiting period of 24 months. The claim is
          therefore not admissible under <span className="mark font-semibold">clause 4.3</span> of the policy.
        </p>
        <div className="slip-in slip-policy my-3 p-3.5 font-sans text-[1.0625rem] leading-snug sm:-mr-14 sm:ml-10" style={{ animationDelay: ".75s" }}>
          <strong className="font-semibold">Your policy says</strong> clause 4.3 is about the first 30 days of cover. Cataract is in 4.2,
          and that 24-month wait ended in March 2026, before the surgery.
        </div>
        <p>
          Further, <span className="mark">the stay in hospital was for less than 24 hours</span> and does not satisfy the definition of hospitalisation.
        </p>
        <div className="slip-in slip-policy my-3 p-3.5 font-sans text-[1.0625rem] leading-snug sm:-mr-14 sm:ml-10" style={{ animationDelay: ".95s" }}>
          <strong className="font-semibold">Your policy says</strong> cataract is a day care procedure, so 24 hours are not needed. See clause 3.5.
        </div>
        <p>In view of the above, we express our inability to pay the claim.</p>
        <div className="slip-in slip-rule mt-3 p-3.5 font-sans text-[1.0625rem] leading-snug sm:-mr-14 sm:ml-10" style={{ animationDelay: "1.15s" }}>
          <strong className="font-semibold">The rules say</strong> a rejection needs approval from the insurer's claims review committee.
          This letter does not mention one.
        </div>
      </article>
      </div>
      <p className="mt-10 text-soft">
        A made-up letter, checked by Dobara.{" "}
        <button type="button" className="link" disabled={busy !== null} onClick={() => start("wrong_clause")}>
          {busy ? "Opening" : "Open the full result"}
        </button>
      </p>
    </div>
  );
}

export function Landing() {
  useTitle("Check a rejected health claim");
  return (
    <>
      <section className="mx-auto grid max-w-7xl items-center gap-x-16 gap-y-12 px-4 pt-8 sm:px-8 sm:pr-16 lg:grid-cols-[1fr_1.05fr] lg:pt-14">
        <div>
          <h1 className="text-[clamp(2.75rem,6.2vw,5rem)] leading-[0.95] font-extrabold" style={{ fontStretch: "76%" }}>
            Your health claim was rejected. Find out if the reason holds up.
          </h1>
          <p className="mt-6 max-w-[34rem] text-xl leading-normal">
            Upload the rejection letter and your policy. Dobara checks every reason the insurer gives against your own policy and
            IRDAI's rules, then writes an appeal you can send.
          </p>
          <div className="mt-8 flex flex-wrap items-center gap-x-6 gap-y-3">
            <Link to="/check" className="btn btn-main min-h-13 px-6 text-xl">Check a claim</Link>
            <a href="#samples" className="link text-lg">Try a sample letter</a>
          </div>
          <p className="mt-5 text-soft">Free. No account. Deleted after 24 hours.</p>
        </div>
        <HeroLetter />
      </section>

      <section className="mx-auto mt-24 max-w-7xl px-4 sm:px-8 lg:mt-32">
        <h2 className="max-w-3xl text-4xl sm:text-5xl">Three documents decide your claim. Each one has a colour.</h2>
        <p className="mt-4 max-w-2xl text-lg">Every point Dobara makes opens to show the exact words behind it. The colour tells you whose words they are.</p>
        <div className="mt-10 grid md:grid-cols-3">
          <div className="slip-letter p-6 md:pb-14">
            <h3 className="text-2xl">The insurer's letter</h3>
            <p className="mt-2">Dobara finds each reason for refusing you and each clause the letter names, even when the wording is vague.</p>
          </div>
          <div className="slip-policy p-6 md:mt-5 md:pb-14">
            <h3 className="text-2xl">Your policy</h3>
            <p className="mt-2">It reads your policy clause by clause to see whether the clause they name says what they claim it says.</p>
          </div>
          <div className="slip-rule p-6 md:mt-10 md:pb-14">
            <h3 className="text-2xl">The rules</h3>
            <p className="mt-2">It tests the reasons against IRDAI's health insurance circular and the Insurance Ombudsman Rules, with a link to each source.</p>
          </div>
        </div>
      </section>

      <section className="mx-auto mt-24 grid max-w-7xl gap-x-16 gap-y-8 px-4 sm:px-8 lg:mt-32 lg:grid-cols-[1fr_1.4fr]">
        <div>
          <h2 className="text-4xl sm:text-5xl">You get three things you can use today</h2>
        </div>
        <dl className="grid gap-7 text-lg">
          <div>
            <dt className="text-2xl font-bold" style={{ fontStretch: "84%" }}>A straight answer</dt>
            <dd className="mt-1 max-w-prose">If the insurer looks right, Dobara says so. A weak appeal costs you weeks, so it is better to know now.</dd>
          </div>
          <div>
            <dt className="text-2xl font-bold" style={{ fontStretch: "84%" }}>An appeal letter you can edit</dt>
            <dd className="mt-1 max-w-prose">Every figure, date and rule in it is checked against the evidence. If you add something the evidence does not show, Dobara points it out.</dd>
          </div>
          <div>
            <dt className="text-2xl font-bold" style={{ fontStretch: "84%" }}>Where to send it, and by when</dt>
            <dd className="mt-1 max-w-prose">First the insurer, then the Insurance Ombudsman, with the dates worked out for your claim.</dd>
          </div>
        </dl>
      </section>

      <section id="samples" className="mx-auto mt-24 max-w-7xl scroll-mt-6 px-4 sm:px-8 lg:mt-32">
        <div className="grid gap-x-16 gap-y-8 lg:grid-cols-[1fr_1.4fr]">
          <div>
            <h2 className="text-4xl sm:text-5xl">No letter with you? Use one of ours.</h2>
            <p className="mt-4 text-lg">These run through the same check as a real case. The last one is a rejection that holds up.</p>
          </div>
          <Samples />
        </div>
      </section>
    </>
  );
}
