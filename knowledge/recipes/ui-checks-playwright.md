# UI check recipes: Playwright + TypeScript

These are copyable checks for the UI quality baseline (`../baselines/ui-quality.md`, AIP-aeom-core-010).
- **Source:** they are taken from PetCare's e2e suite, as of PR #53 (2026-12-05).
- **How to use them:** run each check inside a screen walk, i.e. one function that visits every screen state at
  each width and theme, and returns a list of problems. An empty list means pass.
- **Adapting them:** adjust the scope selectors to the project's layout.

## Screen walk (the frame every check runs in)

- **One table of screen states:** keep it in `e2e/support/screens.ts`. Each entry has a name, a kind (`page` or
  `overlay`) and an `open(page)` that seeds its own data.
- **The cells:** the widths are 390, 820 or 900, and 1280, times every theme. Make every combination a test.
- **A failure** lists `state @ width/theme: problem`.
- **A state that leaves global state behind** (e.g. a waiting service worker) runs **last**, and the table says
  so (DIS-petcare-018 #3).

## <a id="overflow"></a>No sideways scroll, nothing clipped (UQ-02)

```ts
const doc = document.documentElement;
if (doc.scrollWidth - doc.clientWidth > 0) problems.push(`horizontal overflow of ${doc.scrollWidth - doc.clientWidth}px`);
// Clipping: for decorations that overhang their box (rings, halos, badges), check that every ancestor with
// overflow other than visible contains the decoration's rect.
for (const deco of document.querySelectorAll<HTMLElement>('[data-overhang]')) {
  const r = deco.getBoundingClientRect();
  for (let a = deco.parentElement; a; a = a.parentElement) {
    const o = getComputedStyle(a).overflow;
    if (o === 'visible') continue;
    const b = a.getBoundingClientRect();
    if (r.top < b.top || r.left < b.left || r.right > b.right || r.bottom > b.bottom) problems.push(`clipped by ${a.className}`);
  }
}
```

## <a id="hit-target"></a>Hit targets (UQ-08)

```ts
const fine = matchMedia('(min-width: 860px) and (pointer: fine)').matches;
const min = fine ? 31.5 : 43.5;
for (const el of document.querySelectorAll<HTMLElement>('a, button, input:not([type=hidden]), select, textarea, summary, [role=button]')) {
  const r = el.getBoundingClientRect();
  if (r.width === 0 || r.height === 0) continue;
  if (r.width < min || r.height < min) problems.push(`${el.tagName} "${el.innerText.trim().slice(0, 24)}" is ${Math.round(r.width)}x${Math.round(r.height)}`);
}
```

- **Pseudo-element hit areas:** a target enlarged with `::after` (PetCare's `a.pill.lost`, `a.news`) is not
  in its own rect. Probe it with `document.elementFromPoint` at the edges of the 44 px box around its centre, or
  exclude it with a comment naming the CSS rule that enlarges it.

## <a id="label-in-name"></a>Label in name (UQ-09)

axe's `label-content-name-mismatch` is experimental. On PetCare it evaluated nothing on 103 states, even when
enabled, so a direct check is required (DIS-petcare-018 #31):

```ts
const norm = (x: string) => x.replace(/\s+/g, ' ').trim().toLowerCase();
for (const el of document.querySelectorAll<HTMLElement>('button[aria-label], a[aria-label], [role=button][aria-label]')) {
  if (el.getClientRects().length === 0 || el.closest('[aria-hidden="true"], [inert]')) continue;
  const text = norm(el.innerText ?? '');
  const label = norm(el.getAttribute('aria-label') ?? '');
  if (/[\p{L}\p{N}]/u.test(text) && !label.startsWith(text)) problems.push(`"${text}" does not start "${label}"`);
}
```

Write accessible names as `"<visible text>: <context>"`, e.g. "Mark resolved: Ear itch".

## <a id="focus-return"></a>Focus return (UQ-10)

```ts
await opener.click();
await page.keyboard.press('Escape');            // and again for Cancel, Save and a backdrop click
await expect(opener).toBeFocused();
// When the action removes the opener (Delete, Resolve, Done), assert the named fallback instead:
await expect(page.locator('#row-title-123')).toBeFocused();
expect(await page.evaluate(() => document.activeElement === document.body)).toBe(false);
```

- **Remounting a dialog loses focus.** Removing an open `<dialog>` from the DOM drops focus to `body`; calling
  `close()` returns it to the opener. So a dialog's React `key` should change only when it opens, never when it
  closes (PetCare REVIEW_G3 G3-01).
- **Unit-test stubs** of `HTMLDialogElement` must remember the opener, and `close()` must refocus it.

## <a id="breakpoint-state"></a>State kept across a breakpoint (UQ-04)

```ts
await page.setViewportSize({ width: 820, height: 1000 });
await openForm(page);
await page.getByLabel('Name').fill('Typed before resize');
await page.setViewportSize({ width: 1280, height: 800 });   // cross every breakpoint the app has
await expect(page.getByRole('dialog')).toBeVisible();
await expect(page.getByLabel('Name')).toHaveValue('Typed before resize');
```

**The usual cause** is a component tree that differs per breakpoint (a phone sheet vs a desktop dialog). Keep
the form state above the switch, or render one component that restyles instead of remounting.

**Measure only after the layout settled** (see [Wait for proof the app has settled](#settled)). After a resize or a
toggle, wait for the running animations before counting columns or reading a box. PetCare DEF-013 counted Flow
columns while the sidebar was still animating: the count looked stable for several frames, passed 8/8 locally and
failed on CI.

## <a id="settled"></a>Wait for proof the app has settled (DEF-013, DEF-014)

A test waits for **proof**, never for a value that only looks stable. A count that holds for N frames, or a pill
that shows the expected number, proves nothing on a slower machine.

- **After a resize, a toggle or a route change:** wait for the animations in the part you measure to finish.

  ```ts
  export async function animationsSettled(page: Page) {
    await page.evaluate(() =>
      Promise.all(
        document
          .getAnimations()
          // an endless animation (a spinner) never finishes: wait for the finite ones only
          .filter((a) => a.effect?.getComputedTiming().iterations !== Infinity)
          .map((a) => a.finished.catch(() => undefined)), // a cancelled animation rejects: that is settled too
      ),
    );
  }
  await page.setViewportSize({ width: 1180, height: 800 });
  await animationsSettled(page);
  await expect(page.locator('.flow-column')).toHaveCount(3);
  ```

  `document.getAnimations()` covers CSS transitions and animations and Web Animations, including ones that start
  in the frame after the resize; call it after the action. Where the app honours `prefers-reduced-motion`,
  layout tests can also run with `page.emulateMedia({ reducedMotion: 'reduce' })`, which removes most of these
  races at the source. Keep one test with motion on, so the animated path is still covered.
- **After a save:** wait on the save itself, not on what the screen shows. Wait for the request's own response
  (`page.waitForResponse`), or read the stored value back: the API, the database, the IndexedDB outbox in an
  offline-first app. PetCare DEF-014: the sync pill showed a stale 0 right after a save, so `waitSynced` sent
  "Create link" before the card reached the server. The fix polls the outbox count first.
- **Never a fix:** `waitForTimeout`, a sleep, `retries`, `test.slow()`, or a longer timeout. They make the race
  rarer, not gone. `defects.py resolve` (a `test_race`) and `impact.py triage --cause env_timing` refuse a fix
  commit that adds one.
- **Prove it on a slow machine:** `python aeom/scripts/stability.py --project <dir> -- <e2e command>` runs each spec
  the branch can break 5 times with the CPU slowed 4x, through the heavy lock.
  - **Which specs:** the ones the branch changes, plus every spec that reaches a changed file, such as a shared
    helper. With `impact.json` they come from `impact.py`'s selection. PetCare 57d0300 changed only
    `e2e/support/app.ts`, which 47 specs reach. Above 15 specs the run stops: name the specs that use the changed
    code with `--specs`, or pass `--all`.
  - **Chromium only.** CDP's CPU throttle exists only in Chromium. WebKit and Firefox runs repeat at full speed, and
    DEF-014 failed on WebKit. For a WebKit race, repeat more (`--repeat 20`) and prove the wait itself: the read
    back of the stored value, never the pill.
  - **The fixture needs one shared `test`.** Specs that import `test` from `@playwright/test` directly do not get
    it. Export the extended `test` and `expect` from one file (e.g. `e2e/support/test.ts`) and switch the imports
    once, e.g. `sed -i "s#from '@playwright/test'#from './support/test'#" e2e/*.spec.ts` (fix the relative path for
    nested folders). A spec that skips the shared file then runs without the slowdown, and the run warns that no
    throttle was seen.

  The fixture:

  ```ts
  export const test = base.extend<{ cpuThrottle: void }>({
    cpuThrottle: [async ({ page, browserName }, use) => {
      const rate = Number(process.env.AEOM_CPU_THROTTLE ?? 1);
      if (rate > 1 && browserName === 'chromium') {
        const cdp = await page.context().newCDPSession(page);
        await cdp.send('Emulation.setCPUThrottlingRate', { rate });
        console.log(`[aeom] cpu throttle ${rate}x`);
      }
      await use();
    }, { auto: true }],
  });
  ```

## <a id="reduced-motion"></a>Reduced motion (UQ-13)

```ts
await page.emulateMedia({ reducedMotion: 'reduce' });
// Assert transitions are a fade, or none at all:
const d = await page.locator('.page').evaluate((el) => getComputedStyle(el).transitionProperty);
expect(d).not.toMatch(/transform/);
```

## <a id="stale-message"></a>Stale messages (UQ-20)

To test, force an error (e.g. a 429 via `page.route`). Then change the state the error described (e.g. the
resource becomes gone). Assert the old error is gone, and that controls which no longer apply are disabled
(PetCare EVALUATION D-4). For screenshots and evidence, wait out or dismiss toasts first, so no stale toast is
captured.

## <a id="fingerprint"></a>Layout fingerprint (UQ-05)

- **What it records:** per state and width, the sequence of block-level structure (tag + class), not pixels.
  PetCare: `phone-unchanged` compares against `layout-fingerprint.json`, and `FINGERPRINT_WRITE=1` regenerates
  it.
- **Regenerating:** follow it with a diff script against the previous file.
  - Every entry the spec does not list as replaced or added must be byte-identical.
  - New states the spec does not list are left out.
- **Keep modifier classes narrow,** so they don't ripple. PetCare's `hasdot`/`hasbadge` changed 51 entries until
  they were applied only to lost avatars (DIS-petcare-018 #30).
- **Allow-lists:** a visually hidden live region (`.vh`) is not a layout block, so add it to the check's allow-list.
