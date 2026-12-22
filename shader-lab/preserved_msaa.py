"""Stage the Blink-only lab experiment against Chromium 158, failing on drift."""


def transform(source):
    def once(old, new):
        nonlocal source
        if source.count(old) != 1:
            raise ValueError("Re-audit the DrawingBuffer export path")
        source = source.replace(old, new)

    once(
        "  if (preserve_drawing_buffer_ == kDiscard) {\n    // Send the old backbuffer",
        r"""  // A separate multisample framebuffer retains the canvas, including
  // partial updates. Only transfer its single-sample resolve to the consumer.
  // Leave staging formats, implicit resolve and single buffering alone.
  const bool keep_msaa = preserve_drawing_buffer_ != kDiscard &&
      WantExplicitResolve() && multisample_renderbuffer_ &&
      contents_change_resolved_ && !staging_texture_;
  if (keep_msaa) {
    static thread_local bool reported = false;
    if (!reported) {
      fprintf(stderr, "FF_EXPORT_MSAA: preserving sample storage\n");
      reported = true;
    }
    // A later read without an intervening draw must resolve into the
    // replacement texture. Never discard or clear preserved attachments.
    contents_change_resolved_ = false;
  }
  if (preserve_drawing_buffer_ == kDiscard || keep_msaa) {
    // Send the old backbuffer""",
    )
    once(
        "    if (discard_framebuffer_supported_) {\n      const GLenum kAttachments[3]",
        "    if (!keep_msaa && discard_framebuffer_supported_) {\n      const GLenum kAttachments[3]",
    )
    return source
