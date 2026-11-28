import { Info } from "lucide-react";
import { StatusBadge } from "../study/ReviewOutcome";

/** The whole scheduler, explained in one screen. Nothing on the review page is a black box. */
export function HowItWorks() {
  return (
    <details className="cp-card group p-5 open:pb-6">
      <summary className="flex cursor-pointer list-none items-center gap-2 text-sm font-semibold text-ink">
        <Info className="h-4 w-4 text-grape" /> How the review schedule works
        <span className="ml-auto text-xs font-medium text-ink-soft group-open:hidden">show</span>
        <span className="ml-auto hidden text-xs font-medium text-ink-soft group-open:inline">hide</span>
      </summary>
      <div className="mt-4 grid gap-5 text-sm leading-relaxed text-ink-soft md:grid-cols-2">
        <section>
          <h3 className="font-semibold text-ink">Spacing</h3>
          <p className="mt-1">
            Each concept follows the SM-2 rhythm used by Anki: get it right and it comes back after <b>1 day</b>, then <b>3 days</b>, then
            the gap multiplies by the concept&apos;s <i>ease</i> (starts at 2.5). Miss it, or only get it partly right, and it comes
            straight back into today&apos;s queue.
          </p>
        </section>
        <section>
          <h3 className="font-semibold text-ink">Confidence matters</h3>
          <p className="mt-1">
            Before answering you say how sure you are. <b>Certain and right</b> stretches the gap the most. <b>Certain and wrong</b> is the
            strongest warning sign there is, so that concept is marked weak immediately. A lucky guess only barely counts.
          </p>
        </section>
        <section>
          <h3 className="font-semibold text-ink">Mastery</h3>
          <p className="mt-1">
            A weighted average of your recent attempts, where each older attempt counts about two-thirds of the one after it. Missing
            an <i>easy</i> question hurts more than missing a hard one, and getting a hard one right helps more.
          </p>
        </section>
        <section>
          <h3 className="font-semibold text-ink">Statuses</h3>
          <ul className="mt-1 space-y-1.5">
            <li className="flex items-start gap-2">
              <StatusBadge status="weak" className="mt-0.5" /> <span>Certain-but-wrong, missed 2 of the last 3, under half right, or forgotten twice.</span>
            </li>
            <li className="flex items-start gap-2">
              <StatusBadge status="shaky" className="mt-0.5" /> <span>Right only once, or mixed results. Needs a repeat to stick.</span>
            </li>
            <li className="flex items-start gap-2">
              <StatusBadge status="solid" className="mt-0.5" /> <span>Right twice in a row with mastery of 75% or more.</span>
            </li>
            <li className="flex items-start gap-2">
              <StatusBadge status="mastered" className="mt-0.5" /> <span>Four in a row, mastery 90%+, and the next review is two weeks away or more.</span>
            </li>
          </ul>
        </section>
        <section className="md:col-span-2">
          <h3 className="font-semibold text-ink">Today&apos;s queue</h3>
          <p className="mt-1">
            Weak concepts come first (with a harder question type when there is one), then anything whose review date has arrived,
            then concepts you have never practised. If there is room left, it fills up with concepts that are ahead of schedule.
            One question per concept per day, choosing the one you have seen least.
          </p>
        </section>
      </div>
    </details>
  );
}
