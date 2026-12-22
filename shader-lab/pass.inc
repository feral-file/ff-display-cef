    // Opt-in diagnostic protocol. Only an explicitly annotated, offline-audited
    // fragment shader may supply this branch. Never rewrite other programs.
    constexpr char marker[] = "#define FF_CEF_BOUNDED_ALPHA(x, divisor, limit, bound, low)";
    if (mState.getShaderType() == ShaderType::Fragment)
    {
        const auto pos = source.find(marker);
        if (pos != std::string::npos && (pos == 0 || source[pos - 1] == '\n') &&
            source.find(marker, pos + 1) == std::string::npos)
        {
            source.replace(pos, sizeof(marker) - 1, "#define FF_CEF_BOUNDED_ALPHA(x, divisor, limit, bound, low) "
                           "if ((divisor)>0.0 && (x)>=(low) && (x)*(1.0+(bound)/(divisor))<(limit)) discard");
            fprintf(stderr, "FF_CEF_BOUNDED_ALPHA: specialized fragment shader\n");
        }
    }
