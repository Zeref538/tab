# 0015: The demo moves to Vercel, onto the website

Date: 2026-12-25
Status: accepted. Replaces the section "Why Render, not Vercel or Pages" of
[0013](0013-a-hosted-demo-that-keeps-nothing.md). The rest of 0013 still holds.

## The problem

Render's free plan switches the demo off when nobody uses it. The next visitor
waited about a minute (62 seconds, measured once) before the page appeared. Most
people leave before that, so the one part of TAB a stranger can try looked dead.

The demo also had its own address and its own look, apart from the website.

## The decision

The demo is now a page of the website: https://tab-receipts.vercel.app/demo. The
page is a plain file, so it opens at once. Only the reading of a receipt runs as
a Vercel function (`api/index.py`), which uses the same request handler as
`python -m tab.demo`. There is one demo in the code, not two.

`python -m tab.demo` still works on your own computer. It serves a copy of the
same page with everything inside one file, so it loads nothing from outside.

The copy on Render was switched off on 2026-12-25. `render.yaml` and
`tools/render_deploy.sh` were deleted with it. Git still has both, up to commit
`ab099df`.

## What was measured

All on the free plan, in the Singapore region (`sin1`), on the live address.

| | Render | Vercel |
|---|---:|---:|
| page opens after a quiet spell | 62 s (n=1) | 0.2 s (n=1) |
| photo read, server awake | not measured | 4.1 to 4.2 s (n=10) |
| first photo after 25 quiet minutes | not measured | 10.4 and 11.0 s (n=2) |
| photo in a real browser, page work included | not measured | 4.5 to 5.5 s (n=4) |
| PDF read, server awake | not measured | 0.2 s (n=3) |

These are small samples. They are enough to choose a host, not to promise a speed.

The private preview copy read the same photo in 2.2 to 2.9 s. It ran on a newer
processor (one core at 2.9 GHz with AVX-512) than production copies get (two at
2.4 GHz without it). Giving the reader one thread in place of two changed nothing
on a production copy: 4.0 s against 3.9 s (n=8 each). So time the live copy,
not the preview.

## What had to change to fit

- **Size.** Vercel takes 500 MB for a Python function and the first build was
  602 MB. rapidocr asks for the full OpenCV by name while TAB already installs
  the smaller one without windows, so both came along. `api/pyproject.toml`
  leaves the big one out: 394 MB.
- **Upload limit.** Vercel refuses anything over 4.5 MB before TAB's code runs.
  The page shrinks big photos in the browser first, so they work too
  (tried up to 30 MB). A PDF is not shrunk, so its limit is 4 MB and the page says so.
- **Loading the reader.** Vercel pauses the process between requests, so the
  reader loads before the first answer, not in a thread beside it.

## What this costs

- **The request limit is per copy.** 20 a minute per address is counted in
  memory. Vercel can run several copies at once, and each keeps its own count.
  It slows down a careless script. It would not stop a determined one.
- **The free plan has a monthly allowance.** It is
  [4 hours of processor time](https://vercel.com/docs/plans/hobby) every 30 days.
  At 4.4 seconds of it per photo that is about 3,200 photos, and fewer in practice,
  because waking up uses it too. Past it, the reader stops until the 30 days end.
- An uploaded receipt still goes to a server. 0013 says what makes that
  acceptable, and all three points are kept: the page says it beside the upload
  box, three samples are one click away, and nothing is stored.

## What would change this

- Reading that needs more than 2 GB of memory, or a GPU.
- A need for one shared count of requests, which means a store outside the
  function.
