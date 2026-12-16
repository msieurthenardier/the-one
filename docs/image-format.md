# The `image` block

An `image` block is a fenced code block with the language `image` in an assistant reply. Its body is
one stored tool-image id. The chat draws the image as a compact preview card with a View button, and
View opens it in an in-app viewer with zoom and pan. This document specifies the block and what the
chat does with it. The siblings are [chart-format.md](chart-format.md) and
[widget-format.md](widget-format.md). The security reasoning is in `SECURITY-MODEL.md` "Tool images".

## Where the id comes from

An image a tool returned (an MCP browser screenshot, for example) is stored with the chat and given
an id. The tool result's text carries one line per image, which is what the agent reads:

```
[image img_0123456789abcdef, 1280×720 PNG. To show it to the user, put a fenced code block with the info word image and this id in your reply. To look at it again in a later turn, call view_chat_image with this id.]
```

The id is `img_` followed by 16 lowercase hexadecimal digits. An image past the chat's limit (50
stored images) is not stored; its line says so and carries neither instruction, because it can never
be shown or looked at again.

Later turns carry only this line, not the pixels. Every agent (and GleepGlorp) can call
`view_chat_image` with the id to see a stored image of its chat again; the result is the same image with
the same id (`[image img_..., 1280×720 PNG, shown again. To show it ...]`), added to no limit a
second time. An id from another chat, a deleted image or a malformed id gets a short "no stored
image" sentence.

## The tag

````
```image
img_0123456789abcdef
```
````

- The language is exactly `image`, case-sensitive.
- The body, trimmed, is exactly one id. Anything else (no id, two ids, extra words, an id of the
  wrong shape) is an ordinary code block.
- A block whose closing fence never arrives (the turn was stopped or cut off) is an ordinary code
  block.
- Only an **assistant reply** (and an assistant narration in the turn's work group, which is drawn by
  the same path) can show an image in the chat transcript. A user message, a routine-run message and
  a tool result show the same text as a plain code block. Other places that render markdown (the
  GleepGlorp drawer, for one) draw it as a code block too.
- The agent's Rich visuals switch does not matter: the switch governs the platform prompt's visuals
  section, and the app adds no prompt text for images.
- Copy reply copies the raw markdown, the block included.

## What the chat draws

- **The card.** A figure 320 px wide (never wider than its container) holding the image above a
  caption row: "Image from a tool", then "· W × H" once the image has loaded, and a View button
  (`aria-disabled` until the image has loaded; the caption wraps rather than clips). Until it loads, the card reserves a 16:10 box; afterwards the
  box takes the image's own ratio, its height capped at 400 px.
- **Lazy loading.** The `<img>` is `loading="lazy"` and `decoding="async"`, so a chat with many
  images fetches only the ones near the viewport, and the card's box does not jump when one arrives.
  A log pinned to the bottom stays pinned when an image loads late.
- **No streaming draw.** Like charts and widgets, an image block is drawn when its text is rendered
  (a reply when its turn ends; the stored text after a reload), never while it streams. While the turn
  runs, the work group's preview reads "Adding an image" and the block's body never shows.
- **The viewer.** View opens an in-app dialog, "Image from a tool", with the image's size, zoom out,
  the zoom level, zoom in, Fit and 100% (the stored pixels), and the image in a viewport. It opens at
  Fit (the whole image, never upscaled). Zoom steps by 1.25x from Fit up to 400%. Drag pans when the
  image is larger than the viewport; the keys on the viewport are `+` and `-` (zoom), `0` (Fit), `1`
  (100%) and the arrows (pan); Esc closes and focus returns to View.
- **Not available.** When the id is not an image of this chat, or the image fails to load, the card
  becomes a dashed note: "Image not available" and the id in monospace, with no View button. The
  viewer shows the same note if its image fails.

## The route

`GET /api/chat/sessions/{session_id}/images/{image_id}` returns the stored bytes (a re-encoded PNG or
JPEG) with `Cache-Control: no-store`, `X-Content-Type-Options: nosniff`,
`Content-Security-Policy: default-src 'none'` and `Cross-Origin-Resource-Policy: same-origin`. The
route needs the local-API credential (the transcript uses the session cookie). A missing image, an
image of another chat and a malformed id are the same 404.

## On platforms

A reply sent to Discord or Telegram never carries the id or the fence. A top-level `image` block
becomes one line: "🖼️ Image: open this chat in the app to see it." A fence that is not at column 0
(inside a quote or a list) is not converted, as for widgets. Sending the image itself as an
attachment is not done today.
