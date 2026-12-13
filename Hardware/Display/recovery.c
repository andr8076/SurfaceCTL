#include <wayland-client.h>
#include <stdio.h>
#include <stdlib.h>
#include <stdint.h>
#include <string.h>
#include <math.h>
#include "device.h"
#include "management.h"
#define MAX_OUT 32
#define MAX_MODE 256
struct mode {struct kde_output_device_mode_v2 *obj; int w,h,rate,preferred,removed;};
struct output {struct kde_output_device_v2 *obj; struct kde_output_device_mode_v2 *current; char name[128],uuid[128]; int enabled,done,removed,x,y,transform,hdr,mirrored; unsigned priority; double scale; struct mode modes[MAX_MODE]; int nm;};
static struct output outs[MAX_OUT];
static int nout,overflow,result;
static struct wl_display *display;
static struct kde_output_management_v2 *management;
#include "callbacks.h"
static void global(void *data,struct wl_registry *r,uint32_t name,const char *iface,uint32_t ver) {
 if(!strcmp(iface,"kde_output_device_registry_v2") && ver>=21) {
  struct kde_output_device_registry_v2 *reg=wl_registry_bind(r,name,&kde_output_device_registry_v2_interface,21);
  kde_output_device_registry_v2_add_listener(reg,&kde_output_device_registry_v2_callbacks,NULL);
 } else if(!strcmp(iface,"kde_output_management_v2") && ver>=15) {
  management=wl_registry_bind(r,name,&kde_output_management_v2_interface,15);
 }
}
static void global_remove(void *d,struct wl_registry *r,uint32_t name){}
static const struct wl_registry_listener reg_callbacks={global,global_remove};
static int external(struct output *o) {return !strncmp(o->name,"DP-",3)||!strncmp(o->name,"HDMI-",5)||!strncmp(o->name,"DVI-",4)||!strncmp(o->name,"VGA-",4);}
static int target(struct output *o) {return !o->removed && external(o) && !o->enabled && (!o->done || !*o->uuid) && o->nm>0;}
static int valid(struct mode *m){return !m->removed && m->w>0 && m->h>0 && m->rate>0;}
static struct mode *current(struct output *o) {for(int j=0;j<o->nm;j++) if(valid(&o->modes[j]) && o->modes[j].obj==o->current) return &o->modes[j]; return NULL;}
static struct mode *preferred(struct output *o) {
 struct mode *best=NULL;
 for(int j=0;j<o->nm;j++){struct mode *m=&o->modes[j]; if(!valid(m))continue; if(!best || m->preferred>best->preferred || (m->preferred==best->preferred && (m->w*m->h>best->w*best->h || (m->w*m->h==best->w*best->h && m->rate>best->rate))))best=m;}
 return best;
}
static struct mode *limited(struct output *o,struct mode *base,int cap) {
 struct mode *best=NULL;
 for(int j=0;j<o->nm;j++){struct mode *m=&o->modes[j]; if(valid(m)&&m->w==base->w&&m->h==base->h&&m->rate<=cap&&m->rate<=base->rate&&(!best||m->rate>best->rate))best=m;}
 return best?best:base;
}
static int width(struct output *o,struct mode *m){return (int)ceil(((o->transform&1)?m->h:m->w)/(o->scale>0?o->scale:1));}
static int cmp_desc(const void *a,const void *b){return *(const int*)b-*(const int*)a;}
static int apply(int cap,int reduce_existing,int force_sdr8){
 struct mode *chosen[MAX_OUT]={0}; int right=0; unsigned maxprio=0; int active=0,changed=0;
 for(int i=0;i<nout;i++){struct output *o=&outs[i];if(o->removed)continue;
  if(o->enabled){struct mode *m=current(o);if(!m)return -2;active++; if(o->x+width(o,m)>right)right=o->x+width(o,m); if(o->priority>maxprio)maxprio=o->priority;chosen[i]=m;
   if(reduce_existing&&external(o)&&!o->hdr&&!o->mirrored)chosen[i]=limited(o,m,cap);
  } else if(target(o)){struct mode *m=preferred(o);if(!m)return -2;chosen[i]=limited(o,m,cap);changed++;}
 }
 if(!active||!changed)return -2;
 struct kde_output_configuration_v2 *c=kde_output_management_v2_create_configuration(management);
 kde_output_configuration_v2_add_listener(c,&kde_output_configuration_v2_callbacks,NULL);
 for(int i=0;i<nout;i++){struct output *o=&outs[i]; struct mode *m=chosen[i];if(!m)continue;
  if(target(o)){
   kde_output_configuration_v2_mode(c,o->obj,m->obj);
   kde_output_configuration_v2_position(c,o->obj,right,0);
   kde_output_configuration_v2_enable(c,o->obj,1);
   kde_output_configuration_v2_set_priority(c,o->obj,++maxprio);
   right+=width(o,m);
   if(force_sdr8&&!o->hdr)kde_output_configuration_v2_set_max_bits_per_color(c,o->obj,8);
  } else if(o->enabled){
   if(m!=current(o))kde_output_configuration_v2_mode(c,o->obj,m->obj);
   if(o->priority)kde_output_configuration_v2_set_priority(c,o->obj,o->priority);
   if(force_sdr8&&external(o)&&!o->hdr&&!o->mirrored)kde_output_configuration_v2_set_max_bits_per_color(c,o->obj,8);
  }
  fprintf(stderr,"%s %dx%d %.3f Hz%s\n",o->name,m->w,m->h,m->rate/1000.,target(o)?" (recover)":"");
 }
 result=0;kde_output_configuration_v2_apply(c);
 while(!result)if(wl_display_dispatch(display)<0)return -2;
 int r=result;kde_output_configuration_v2_destroy(c);if(wl_display_roundtrip(display)<0)return -2;
 return r;
}
static int selftest(void) {
 struct output o={0};o.nm=4;o.modes[0]=(struct mode){.w=2560,.h=1440,.rate=100000};
 o.modes[1]=(struct mode){.w=2560,.h=1440,.rate=59950,.preferred=1};o.modes[2]=(struct mode){.w=2560,.h=1440,.rate=74970};o.modes[3]=(struct mode){.w=1920,.h=1080,.rate=60000};
 if(preferred(&o)!=&o.modes[1]||limited(&o,&o.modes[0],80000)!=&o.modes[2]||limited(&o,&o.modes[0],60000)!=&o.modes[1])return 1;
 strcpy(o.name,"DP-99"); if(!target(&o))return 1; o.done=1;strcpy(o.uuid,"valid");if(target(&o))return 1; o.enabled=1;o.uuid[0]=0;if(target(&o))return 1; puts("Mode selection and intentional-disable guard: PASS");return 0;
}
int main(int argc,char **argv){
 if(argc>1&&!strcmp(argv[1],"--self-test"))return selftest();
 int probe=argc>1&&!strcmp(argv[1],"--probe");
 display=wl_display_connect(NULL);if(!display)return 2;
 struct wl_registry *r=wl_display_get_registry(display);wl_registry_add_listener(r,&reg_callbacks,NULL);
 if(wl_display_roundtrip(display)<0||wl_display_roundtrip(display)<0||wl_display_roundtrip(display)<0||!management||overflow)return 2;
 int missing=0;int caps[MAX_OUT*MAX_MODE],nc=0;
 for(int i=0;i<nout;i++){struct output *o=&outs[i];if(o->removed)continue;
  if(probe||target(o))printf("%s enabled=%d complete=%d uuid=%s modes=%d recovery=%d\n",o->name,o->enabled,o->done,*o->uuid?o->uuid:"<empty>",o->nm,target(o));
  if(target(o))missing++;
  if(external(o)&&(o->enabled||target(o))){struct mode *base=o->enabled?current(o):preferred(o);if(base)for(int j=0;j<o->nm;j++){struct mode *m=&o->modes[j];if(valid(m)&&m->w==base->w&&m->h==base->h&&m->rate<base->rate)caps[nc++]=m->rate;}}
 }
 if(!missing||probe){if(probe)printf("Recovery candidates: %d\n",missing);wl_display_disconnect(display);return 0;}
 int rc=apply(1000000,0,0);if(rc==1)goto success;if(rc==-2)return 2;
 qsort(caps,nc,sizeof(int),cmp_desc);
 int tries=0,last=-1;
 for(int i=0;i<nc&&tries<5;i++){if(caps[i]==last)continue;last=caps[i];tries++;rc=apply(caps[i],0,0);if(rc==1)goto success;if(rc==-2)return 2;}
 rc=apply(1000000,0,1);if(rc==1)goto success;if(rc==-2)return 2;
 tries=0;last=-1;
 for(int i=0;i<nc&&tries<6;i++){if(caps[i]==last)continue;last=caps[i];tries++;rc=apply(caps[i],1,1);if(rc==1)goto success;if(rc==-2)return 2;}
 fprintf(stderr,"No compatible native-resolution configuration found; leaving existing screens unchanged.\n");return 3;
 success: puts("KWin accepted dynamic display recovery");wl_display_disconnect(display);return 0;
}
