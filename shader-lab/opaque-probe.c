// cc -std=c11 -O2 -Wall -Wextra -Werror opaque-probe.c -o opaque-probe $(pkg-config --libs --cflags egl glesv2 gbm libdrm)
// ./opaque-probe /dev/dri/renderD128 1920 1920
#define _GNU_SOURCE
#include <EGL/egl.h>
#include <EGL/eglext.h>
#include <GLES3/gl3.h>
#include <GLES2/gl2ext.h>
#include <gbm.h>
#include <drm_fourcc.h>
#include <fcntl.h>
#include <unistd.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#define CHECK(x) do { if (!(x)) {fprintf(stderr, "line %d: %s failed, EGL %x GL %x\n", __LINE__, #x, eglGetError(), glGetError());exit(2);} } while(0)
static GLuint shader(GLenum kind, const char *s) {
    GLuint sh=glCreateShader(kind);
    glShaderSource(sh,1,&s,NULL);
    glCompileShader(sh);
    GLint ok;
    glGetShaderiv(sh, GL_COMPILE_STATUS,&ok);
    CHECK(ok);
    return sh;
}
static GLuint texture(void) {
    GLuint t;
    glGenTextures(1,&t);
    glBindTexture(GL_TEXTURE_2D,t);
    glTexParameteri(GL_TEXTURE_2D,GL_TEXTURE_MIN_FILTER,GL_LINEAR);
    glTexParameteri(GL_TEXTURE_2D,GL_TEXTURE_MAG_FILTER,GL_LINEAR);
    glTexParameteri(GL_TEXTURE_2D,GL_TEXTURE_WRAP_S,GL_CLAMP_TO_EDGE);
    glTexParameteri(GL_TEXTURE_2D,GL_TEXTURE_WRAP_T,GL_CLAMP_TO_EDGE);
    return t;
}
static void draw(GLuint tex,int x,int y,int w,int h) {
    glViewport(x,y,w,h);
    glBindTexture(GL_TEXTURE_2D,tex);
    glDrawArrays(GL_TRIANGLE_STRIP,0,4);
}
int main(int argc,char **argv) {
    CHECK(argc==4);
    int w=atoi(argv[2]),h=atoi(argv[3]);
    CHECK(w>=64 && h>=64 && w<=8192 && h<=8192);
    size_t n=(size_t)w*h*4;
    unsigned char *ref=malloc(n), *alt=malloc(n);
    CHECK(ref && alt);
    CHECK(!strncmp(argv[1],"/dev/dri/renderD",16));
    int fd=open(argv[1],O_RDWR | O_CLOEXEC);
    CHECK(fd>=0);
    struct gbm_device *dev=gbm_create_device(fd);
    CHECK(dev);
    EGLDisplay d=eglGetPlatformDisplay(EGL_PLATFORM_GBM_KHR,dev,NULL);
    CHECK(eglInitialize(d,NULL,NULL));
    EGLint attrs[]={EGL_CONTEXT_CLIENT_VERSION,3,EGL_NONE};
    EGLContext ctx=eglCreateContext(d,EGL_NO_CONFIG_KHR,EGL_NO_CONTEXT,attrs);
    CHECK(ctx && eglMakeCurrent(d,EGL_NO_SURFACE,EGL_NO_SURFACE,ctx));
    printf("GPU %s %s\n",glGetString(GL_RENDERER),glGetString(GL_VERSION));
    PFNEGLCREATEIMAGEKHRPROC create=(PFNEGLCREATEIMAGEKHRPROC)eglGetProcAddress("eglCreateImageKHR");
    PFNEGLDESTROYIMAGEKHRPROC release=(PFNEGLDESTROYIMAGEKHRPROC)eglGetProcAddress("eglDestroyImageKHR");
    PFNGLEGLIMAGETARGETTEXTURE2DOESPROC bind=(PFNGLEGLIMAGETARGETTEXTURE2DOESPROC)eglGetProcAddress("glEGLImageTargetTexture2DOES");
    CHECK(create && bind && release);
    GLuint p=glCreateProgram();
    glAttachShader(p,shader(GL_VERTEX_SHADER,"#version 300 es\nconst vec2 p[4]=vec2[4](vec2(-1,-1),vec2(1,-1),vec2(-1,1),vec2(1,1));out vec2 uv;void main(){gl_Position=vec4(p[gl_VertexID],0,1);uv=vec2((p[gl_VertexID].x+1.)/2.,(1.-p[gl_VertexID].y)/2.);}"));
    glAttachShader(p,shader(GL_FRAGMENT_SHADER,"#version 300 es\nprecision mediump float;in vec2 uv;uniform sampler2D tex;uniform float opacity;out vec4 color;void main(){color=texture(tex,uv)*opacity;}"));
    glLinkProgram(p);
    GLint ok;
    glGetProgramiv(p,GL_LINK_STATUS,&ok);
    CHECK(ok);
    glUseProgram(p);
    glUniform1i(glGetUniformLocation(p,"tex"),0);
    glUniform1f(glGetUniformLocation(p,"opacity"),1.f);
    GLuint target=texture(),fb;
    glTexStorage2D(GL_TEXTURE_2D,1,GL_RGBA8,w,h);
    glGenFramebuffers(1,&fb);
    glBindFramebuffer(GL_FRAMEBUFFER,fb);
    glFramebufferTexture2D(GL_FRAMEBUFFER,GL_COLOR_ATTACHMENT0,GL_TEXTURE_2D,target,0);
    CHECK(glCheckFramebufferStatus(GL_FRAMEBUFFER)==GL_FRAMEBUFFER_COMPLETE);
    GLuint ui=texture();
    const unsigned char pixels[]={0,0,0,0,128,64,0,128,0,64,128,128,255,255,255,255};
    glTexImage2D(GL_TEXTURE_2D,0,GL_RGBA8,2,2,0,GL_RGBA,GL_UNSIGNED_BYTE,pixels);
    glBlendFunc(GL_ONE,GL_ONE_MINUS_SRC_ALPHA);
        // CPU-map one supported linear 32-bit allocation format. The
        // importer interprets the four bytes as XRGB or XBGR below.
        struct gbm_bo *bo=gbm_bo_create(dev,w,h,DRM_FORMAT_XRGB8888,GBM_BO_USE_LINEAR|GBM_BO_USE_RENDERING);
        CHECK(bo && gbm_bo_get_plane_count(bo)==1);
        uint32_t stride;
        void *cookie;
        unsigned char *map=gbm_bo_map(bo,0,0,w,h,GBM_BO_TRANSFER_WRITE,&stride,&cookie);
        CHECK(map);
        for(int y=0;y<h;y++) for(int x=0;x<w;x++){
            unsigned char *b=map+y*stride+x*4;
            b[0]=x; b[1]=y; b[2]=x^y; b[3]=(x+y)%256;
        }
        gbm_bo_unmap(bo,cookie);
    for(int f=0;f<2;f++){
        uint32_t fmt=f?DRM_FORMAT_XBGR8888:DRM_FORMAT_XRGB8888;
        int dm=gbm_bo_get_fd(bo);
        CHECK(dm>=0);
        uint64_t mod=gbm_bo_get_modifier(bo);
        CHECK(mod==DRM_FORMAT_MOD_LINEAR || mod==DRM_FORMAT_MOD_INVALID);
        EGLint a[]={EGL_WIDTH,w,EGL_HEIGHT,h,EGL_LINUX_DRM_FOURCC_EXT,fmt,
            EGL_DMA_BUF_PLANE0_FD_EXT,dm,EGL_DMA_BUF_PLANE0_OFFSET_EXT,gbm_bo_get_offset(bo,0),
            EGL_DMA_BUF_PLANE0_PITCH_EXT,gbm_bo_get_stride(bo),
            EGL_DMA_BUF_PLANE0_MODIFIER_LO_EXT,0,EGL_DMA_BUF_PLANE0_MODIFIER_HI_EXT,0,EGL_NONE};
        if(mod==DRM_FORMAT_MOD_INVALID) a[12]=EGL_NONE;
        EGLImageKHR image=create(d,EGL_NO_CONTEXT,EGL_LINUX_DMA_BUF_EXT,NULL,a);
        CHECK(image);
        GLuint art=texture();
        bind(GL_TEXTURE_2D,image);
        CHECK(release(d,image));
        close(dm);
        CHECK(glGetError()==GL_NO_ERROR);
        for(int overlays=0;overlays<=1;overlays++){
            for(int fast=0;fast<=1;fast++){
                // Poison the retained destination with different color and alpha.
                glClearColor(fast?1.f:.2f,fast?0.f:.4f,.75f,fast?0.f:1.f);
                glClear(GL_COLOR_BUFFER_BIT);
                if(fast) glDisable(GL_BLEND); else glEnable(GL_BLEND);
                draw(art,0,0,w,h);
                glEnable(GL_BLEND);
                if(overlays){
                    draw(ui,w/8,h/8,w/2,h/3);
                    draw(ui,w/3,h/4,40,40);
                }
                glReadPixels(0,0,w,h,GL_RGBA,GL_UNSIGNED_BYTE,fast?alt:ref);
                CHECK(glGetError()==GL_NO_ERROR);
            }
            size_t diff=0,alpha=0;
            for(size_t i=0;i<n;i++){
                diff+=ref[i]!=alt[i];
                alpha+=(i%4==3 && alt[i]!=255);
            }
            printf("%s %dx%d overlays=%d differing_bytes=%zu nonopaque_pixels=%zu\n",
                   f?"XBGR":"XRGB",w,h,overlays,diff,alpha);
            CHECK(!diff && !alpha && memcmp(ref,ref+4*32,4)!=0);
        }
        glDeleteTextures(1,&art);
    }
    gbm_bo_destroy(bo);
    eglMakeCurrent(d,EGL_NO_SURFACE,EGL_NO_SURFACE,EGL_NO_CONTEXT);
    eglDestroyContext(d,ctx);
    eglTerminate(d);
    gbm_device_destroy(dev);
    close(fd);
    free(ref);
    free(alt);
    return 0;
}
