"""Pinned lab transforms for Chromium 158. No changes to release sources."""


def once(source, before, after):
    if source.count(before) != 1:
        raise ValueError("Re-audit Chromium anchor " + before)
    return source.replace(before, after)


def webgl(source):
    source = once(
        source,
        "namespace blink {",
        """namespace blink {
extern thread_local gpu::gles2::GLES2Interface* ff_quad_context;
""",
    )
    # Validate even on cache hits. Use Blink's context-owned binding records,
    # which already follow object deletion, context loss and VAO switches.
    source = once(
        source,
        """  if (!ValidateAndUpdateBufferBindTarget("bindBuffer", target, buffer))
    return;
  ContextGL()->BindBuffer(target, ObjectOrZero(buffer));""",
        """  const bool repeat = !IsWebGL2() && buffer && target == GL_ARRAY_BUFFER &&
                      bound_array_buffer_.Get() == buffer;
  if (!ValidateAndUpdateBufferBindTarget("bindBuffer", target, buffer))
    return;
  if (repeat) {
    static thread_local bool logged = false;
    if (!logged) fprintf(stderr, "FF_BIND_CACHE: array\\n");
    logged = true;
    return;
  }
  ContextGL()->BindBuffer(target, ObjectOrZero(buffer));""",
    )
    return once(
        source,
        """  POPULATE_TEX_IMAGE_2D_PARAMS(params, kSourceHTMLCanvasElement);
  ExecutionContext* execution_context = ExecutionContext::From(script_state);
  TexImageHelperCanvasRenderingContextHost(
      execution_context->GetSecurityOrigin(), params, context_host,
      exception_state);""",
        """  POPULATE_TEX_IMAGE_2D_PARAMS(params, kSourceHTMLCanvasElement);
  ExecutionContext* execution_context = ExecutionContext::From(script_state);
  // Explicit one-shot lab command. The fixture reserves a scratch texture
  // and requests a draw of six unsigned-short indices using unit zero.
  // Normal texImage2D calls retain ordinary persistent snapshot semantics.
  const bool quad = std::getenv("FF_LAB_QUAD") && canvas() && canvas()->GetIdAttribute() == "ff-lab-sample-once" &&
      !IsWebGL2() && context_host != Host() && !active_texture_unit_ &&
      target == GL_TEXTURE_2D && level == 0 && internalformat == GL_RGBA &&
      format == GL_RGBA && type == GL_UNSIGNED_BYTE && !isContextLost() &&
      !framebuffer_binding_ && !ff_quad_context;
  if (!quad) {
    TexImageHelperCanvasRenderingContextHost(
        execution_context->GetSecurityOrigin(), params, context_host, exception_state);
    return;
  }
  if (!ValidateDrawElements("drawElements", GL_UNSIGNED_SHORT, 0)) return;
  DrawWrapper("drawElements", CanvasPerformanceMonitor::DrawType::kDrawElements, [&]() {
    ff_quad_context = ContextGL();
    TexImageHelperCanvasRenderingContextHost(
        execution_context->GetSecurityOrigin(), params, context_host, exception_state);
    // If the GPU transfer never ran, validation failed or this path is
    // unsupported. Never draw a previous scratch image after an error.
    if (ff_quad_context)
      fprintf(stderr, "FF_QUAD_REJECT: no GPU transfer\\n");
    ff_quad_context = nullptr;
  });""",
    )


def drawing(source):
    source = once(
        source,
        "namespace blink {",
        """namespace blink {
thread_local gpu::gles2::GLES2Interface* ff_quad_context = nullptr;
""",
    )
    anchor = "    dst_gl->CopySubTextureCHROMIUM("
    source = once(
        source,
        anchor,
        """    const bool borrow = ff_quad_context == dst_gl && dst_gl != gl_ &&
        dst_texture_target == GL_TEXTURE_2D && dst_level == 0 &&
        src_shared_image->GetTextureTarget() == GL_TEXTURE_2D &&
        src_rect == gfx::Rect(size_) && dst_texture_offset == gfx::Point() &&
        src_buffer == kBackBuffer && !staging_texture_ &&
        requested_format_ == GL_RGBA8 && src_alpha_type == dst_alpha_type &&
        !do_flip_y && !unpack_premultiply_alpha_needed && !unpack_unpremultiply_alpha_needed;
    if (borrow) {
      // This temporary GL import cannot escape the producer's read fence.
      // A dedicated fixture sampler uses LINEAR and CLAMP_TO_EDGE.
      ff_quad_context = nullptr;
      dst_gl->BindTexture(GL_TEXTURE_2D, src_si_access->texture_id());
      dst_gl->TexParameteri(GL_TEXTURE_2D, GL_TEXTURE_MIN_FILTER, GL_LINEAR);
      dst_gl->TexParameteri(GL_TEXTURE_2D, GL_TEXTURE_MAG_FILTER, GL_LINEAR);
      dst_gl->TexParameteri(GL_TEXTURE_2D, GL_TEXTURE_WRAP_S, GL_CLAMP_TO_EDGE);
      dst_gl->TexParameteri(GL_TEXTURE_2D, GL_TEXTURE_WRAP_T, GL_CLAMP_TO_EDGE);
      dst_gl->DrawElements(GL_TRIANGLES, 6, GL_UNSIGNED_SHORT, nullptr);
      dst_gl->BindTexture(GL_TEXTURE_2D, dst_texture);
      static thread_local bool logged = false;
      if (!logged) fprintf(stderr, "FF_QUAD_SHARE: borrowed\\n");
      logged = true;
    } else {
  """ + anchor,
    )
    end = "        unpack_unpremultiply_alpha_needed);"
    return once(
        source,
        end,
        end + """
      if (ff_quad_context == dst_gl) {
        ff_quad_context = nullptr;
        dst_gl->BindTexture(GL_TEXTURE_2D, dst_texture);
        dst_gl->DrawElements(GL_TRIANGLES, 6, GL_UNSIGNED_SHORT, nullptr);
        static thread_local bool logged = false;
        if (!logged) fprintf(stderr, "FF_QUAD_COPY: converted\\n");
        logged = true;
      }
    }""",
    )
