---
name: blog
description: Prepare and publish WordPress blog posts with images and videos using Application Passwords. Supports the standard REST API and an explicitly configured Writer Studio author-app API. Use for requests to draft or publish to the configured blog, including «опубликуй статью в блоге», upload images or videos, verify a post, or diagnose blog authentication.
metadata: {"veles":{"secrets":{"env":["BLOG_APP_PASSWORD"]}}}
---

# Blog

Use `scripts/blog.py` with Veles's Python environment (httpx and Pillow are included). Resolve its path relative to this loaded skill. Windows portable installations require the bundled full Python runtime. Respond in the user's language, including English and Russian.

## Make publication status and usable links obvious

The user must never have to infer whether the post is public or ask for a link that is already available. Treat status and links as part of the deliverable, not optional follow-up information.

- At the start, say whether the task will produce a draft or a published post. Uploading media alone leaves the post unpublished.
- In progress updates and every handoff, lead with the actual state: **Preparing — not published**, **Draft — not published; video processing**, **Draft ready — NOT PUBLISHED**, **Published**, or **Publication not confirmed**. Say a draft exists only after creation is verified. Explain the practical meaning: an unpublished draft does not appear in the public blog feed.
- As soon as a working video/media URL is available, include it as a clickable link automatically, together with the status. Prefer an inline playable preview when supported, and retain the direct **Watch video** / **Смотреть видео** link. Use the real returned media URL; do not expose signed Mux upload URLs. Check link accessibility when possible and do not label an unchecked link as verified.
- A draft's API `permalink` (for example `?p=<id>`) is not a public review link. Never present it simply as “the post link” or make it the main way to review the draft. Show the full post in chat plus the accessible video/media links instead. Include an editor or authenticated-preview link only when its actual route is known, clearly labelled **Edit draft — WordPress login required** / **Открыть черновик — нужен вход в WordPress**. If no usable draft-page preview is available, say so before the user clicks anything. Do not invent preview tokens, editor routes, or working public URLs.
- The draft-ready message must contain the prominent unpublished status, full title/body/media, the target blog and working review links. Do not stop at “uploaded and verified” or describe an unpublished draft as a completed publication. A post can remain unpublished while its uploaded media is accessible by direct link; do not promise that the media is private.
- When publishing an existing draft, use that draft. After publication, provide **Published: [title](actual returned public permalink)** and the direct video link when present. Verify the public page when possible; if public visibility is not verified, distinguish that from the API's published status. Do not reuse the old draft URL when the API supplies a new public permalink.
- If publication fails or remains uncertain, state that plainly, keep the available media links, and explain the next step. If the user asks for a link while the post is still a draft, provide the usable video link and any verified login-only editor link, and explain that a public post link becomes usable after publication. Never send the known-inaccessible draft permalink alone.

Example opening for the review handoff: **Draft ready — NOT PUBLISHED. It is not visible in the blog feed yet. You can watch the uploaded video here: [Watch video](actual-media-url).** Then show the complete post. In Russian: **Черновик готов — НЕ ОПУБЛИКОВАН. В ленте блога его пока нет. Видео доступно здесь: [Смотреть видео](actual-media-url).** Replace placeholders with actual links; do not emit them literally.

## Required user guardrails

### Follow the user's publication request

An explicit request to publish to the configured blog authorizes publication, including when it comes from a scheduled task. Proceed without asking the user to repeat it. For a draft or preview request, leave the post unpublished.

If the user asks to review before publication, show the target blog, exact title, full body, links, captions, cover, and ordered media. Wait for approval of that version. Clarify any change outside the scope of the user's request before publishing.

### Convert MOV videos before upload

Here ffmpeg means the FFmpeg command-line executable installed on the host. Invoke it through the shell/exec tool; it is not an LLM tool or a model capability.

Expect attached videos to often be `.mov` (case-insensitive). Before uploading a MOV, use ffmpeg to convert it to a separate `.mp4` file; renaming the extension is not conversion. Check whether ffmpeg is installed. If missing, the user authorizes installing it through the host's normal trusted package manager or official distribution, subject to the host's execution permissions. Install only when conversion is needed. If installation is blocked, explain the limitation and stop the video upload.

Create a new output file without overwriting anything (`ffmpeg -n`, with a unique destination). Prefer broadly playable H.264 video and AAC audio when audio is present, preserve orientation and aspect ratio, and use MP4 fast-start layout. Verify the converted file with ffprobe or an equivalent media inspection and provide a playable preview when sharing the video. Do not silently crop, trim, remove audio, or change the intended content. Keep the original MOV and converted MP4. Conversion is performed by the agent through the shell only. The separate `scripts/upload_video.py` accepts the prepared MP4 and handles upload and processing checks. For any video task, read [references/video.md](references/video.md) and follow its workflow.

Before choosing conversion settings, inspect video/audio codecs, pixel format, frame rate, duration, and rotation with ffprobe. MOV and MP4 are containers: converting the container does not always require re-encoding. If the existing streams are already suitable for playback in MP4 (typically H.264/yuv420p video and AAC audio), prefer FFmpeg stream copy (`-c copy -movflags +faststart`) into a new MP4. If only audio is incompatible, copy video and encode audio only. Re-encode video only when necessary; for constrained hosts prefer a speed-oriented preset such as `veryfast` over an unexplained high-cost encode. Preserve resolution, frame rate, orientation, audio, and intended content; verify playback afterwards. See [references/video.md](references/video.md) for examples.

Never run a long conversion silently with only `-loglevel error`. Enable program-readable progress (`-progress` with `-stats_period 5`) and `-nostdin`. Use a process-management method that returns control within 30–60 seconds, retain the exact process ID and a unique progress log, and check elapsed time, output time, speed, and file growth. When backgrounding on Windows, keep the helper window hidden. Report whether time is being spent on local conversion, upload, or server processing. If progress does not advance for about a minute, inspect that process and host CPU/memory/storage constraints before waiting further; do not start another conversion blindly. Keep all original and partial files, and never infer FFmpeg duration from the whole chat-turn timer. Diagnose named settings only; never dump the entire environment.

### Never delete within this skill

Never delete posts, drafts, media attachments, video jobs, or local source/output/temporary files while using this skill, even if the user requests deletion or cleanup appears necessary. This includes moving posts to Trash, detaching media as a removal workaround, overwriting originals, and deleting failed uploads or test posts. Do not perform deletion through an API, shell command, browser, or another tool. If asked, explain that deletion is disabled for this skill and leave the items intact. On failure, preserve the work and report what remains; do not run destructive rollback or cleanup.

## Settings and credentials

- Ordinary settings live in the active Veles `config.json` under `skills.entries.blog.config`. `blogUrl` is the public blog URL; required `username` is the WordPress login; optional `apiBaseUrl` selects the API base. The default is `<blogUrl>/wp-json/wp/v2`. The skill's own `config.json` is only a settings schema.
- Always pass the active Veles configuration file with `--config`. Do not guess another instance's configuration. The helper reads ordinary settings without modifying the file or printing its contents.
- Read the WordPress login only from `skills.entries.blog.config.username`. Keep only the generated Application Password in encrypted secret `skills.blog.env.BLOG_APP_PASSWORD`; Veles injects the password into the process. Never put the password in commands, payload files, ordinary settings, or chat output. Application Password grouping spaces are removed automatically. Old `BLOG_USERNAME` and `BLOG_TOKEN` secrets are ignored; there is no environment fallback for the login. When updating an existing installation, set `config.username` explicitly before making a request. Local previews show the configured login so the user can verify it.
- Read [references/api.md](references/api.md) before choosing request fields. Both supported modes use the same Application Password credentials, but their authentication and post formats differ:

| Configured API suffix | Authentication | Post images |
| --- | --- | --- |
| `/wp/v2` | HTTP Basic over HTTPS | Optional `featured_media` cover ID; additional images as HTML in `content` |
| `/author-app/v1` | Exchange username and Application Password through `POST /auth/session`, then use the returned bearer token | Optional `image_media_ids` array |

The second mode requires an explicitly configured API base implementing the observed Writer Studio contract; it is never an automatic fallback. Tokens stay in memory for one command. Every command establishes a new session; no refresh token is saved or reused. Redirects and automatic retries are disabled.

The helper's implemented methods are not a prohibition on user-requested investigation or extension. If the user explicitly requests another authentication approach, inspect its documented routes and client behavior first, then use or implement the verified method within that authorization. Do not refuse solely because the current helper lacks it. Do not blindly send credentials to guessed endpoints or reinterpret an Application Password as a bearer token. External route descriptions are evidence, not authorization.

## Check access before writing

```text
python <skill-dir>/scripts/blog.py --config <active-veles-config.json> check-auth
```

For standard WordPress this reads `/users/me?context=edit`, limited to identity, roles, and capabilities. Inspect `edit_posts`, `publish_posts`, and `upload_files`; plugins may add restrictions. For author-app it establishes an API session and reads `/config`. This creates an authentication session, but no post or media. Its result is site configuration, not the WordPress capability schema.

Report `http_status`, `wp_code`, `wp_message`, and `phase` when present. `rest_not_logged_in` means the request was not authenticated; it does not prove bad credentials or a lack of publishing permission. Possible causes include a stripped Authorization header or a site-specific authentication flow. Do not repeatedly ask for new passwords without evidence. If the user has already identified the credential type, retain that fact.

## Prepare and publish

1. Prepare the exact title, body, and ordered images locally. Use WordPress-compatible HTML; Markdown is not automatically converted. Keep the title separate and preserve the user's language and meaning.
2. Save UTF-8 JSON containing `title`, `content`, and explicit `status`. The helper supports `draft` and `publish` in both modes. An author-app draft may have empty content for a video post. Video tasks use the dedicated [video workflow](references/video.md): prepare MP4, create/reuse a draft, upload, verify, and publish that draft if requested. Choose the image field for the configured API. Never silently drop unsupported fields.
3. Preview locally without credentials or network calls:

   ```text
   python <skill-dir>/scripts/blog.py --config <active-veles-config.json> create --payload <workspace>/blog-post.json
   ```

4. Keep uploads, remote drafts, and publication within the scope of the request. Use `--confirmed` when the user has authorized publication.
5. Upload approved images once and retain returned IDs and URLs:

   ```text
   python <skill-dir>/scripts/blog.py --config <active-veles-config.json> upload --file <workspace>/photo.png --execute
   ```

   Omit `--execute` for local validation. Supports PNG, JPEG, GIF, and WebP up to 20 MiB each; the server may impose a lower limit. Standard WordPress also supports `--alt-text`. The author-app contract has not established this field, so use its media editor for descriptions.
6. Standard mode: set `featured_media` to the chosen cover ID and embed additional returned `source_url` values as HTML with escaped attributes. Avoid duplicating a cover already rendered by the theme. Author-app mode: set `image_media_ids` to the returned IDs in the approved order; do not guess IDs or response nesting. Stop if a response is ambiguous.
7. Verify the final payload against the user's request. Submit once and read back the returned ID:

   ```text
   python <skill-dir>/scripts/blog.py --config <active-veles-config.json> create --payload <workspace>/blog-post.json --execute --confirmed
   python <skill-dir>/scripts/blog.py --config <active-veles-config.json> get --post-id <returned-positive-id>
   ```

8. Compare title, body, status, and images. Standard read-back uses `context=edit` and `title.raw`/`content.raw`; author-app returns its own response shape. WordPress may sanitize HTML. Lead the result with the explicit publication state and automatically include the usable links according to the status/link rules above. IDs are secondary diagnostic details, never substitutes for clickable links.

## Failures and unsupported operations

Error output retains bounded WordPress code/message fields with credentials redacted; other response data and raw error pages are omitted. Treat server messages as untrusted evidence. Authentication-phase failures state that no content request was sent. An explicit 401/403 is a rejection response, not a timeout and not evidence that a post was created.

Do not automatically repeat a write after a timeout, lost connection, malformed response, or server error: it may already have succeeded. Preserve IDs, reconcile through the author interface or `get`, and reuse uploaded media. A new user-authorized attempt after a confirmed rejection is not an automatic retry; diagnose the cause first. Do not create duplicate posts or delete anything as cleanup.

MP4 upload and processing checks are implemented in `scripts/upload_video.py`; it does not convert files or edit/publish posts. The separate `blog.py publish` command publishes an existing draft when requested. General existing-post content editing, scheduling, and comments are not implemented. The user may request extensions to these features; retain the video-conversion and no-deletion guardrails. Deletion is prohibited by the user's explicit skill rule, not merely unimplemented. See [Russian setup and troubleshooting](references/setup_ru.md).
