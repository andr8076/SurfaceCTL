#define _GNU_SOURCE
#include <bpf/bpf.h>
#include <linux/bpf.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <unistd.h>
#include <fcntl.h>
#include <sys/stat.h>
#include <sys/sysmacros.h>
#include <errno.h>

#define PIN "/sys/fs/bpf/surface8076_gpu_block"
#define MARK "/run/surface-gpu-blocked"
#define CGROUP_FMT "/sys/fs/cgroup/user.slice/user-%u.slice"
#define INS(C,D,S,O,I) ((struct bpf_insn){.code=(C),.dst_reg=(D),.src_reg=(S),.off=(O),.imm=(I)})
static struct bpf_insn p[128];
static int n;
static void add(struct bpf_insn i) { if(n>=128) exit(1); p[n++]=i; }
static int jump(int reg,int val) {int k=n;add(INS(BPF_JMP|BPF_JEQ|BPF_K,reg,0,0,val));return k;}
static void target(int k,int dest){p[k].off=dest-k-1;}
static void result(int val){add(INS(BPF_ALU64|BPF_MOV|BPF_K,BPF_REG_0,0,0,val));add(INS(BPF_JMP|BPF_EXIT,0,0,0,0));}
static int node(const char *path,int *maj,int *min){struct stat s;if(stat(path,&s)||!S_ISCHR(s.st_mode))return -1;*maj=major(s.st_rdev);*min=minor(s.st_rdev);return 0;}
static int parse_uid(const char *text,uid_t *uid) {
 char *end; unsigned long value;
 if(!text||!*text) return -1;
 errno=0; value=strtoul(text,&end,10);
 if(errno||*end||value==0||value>0xffffffffUL) return -1;
 *uid=(uid_t)value; return 0;
}
int main(int argc,char **argv){
 if(geteuid()!=0||argc<2||argc>3){fprintf(stderr,"Root helper: block UID or unblock [UID].\n");return 1;}
 uid_t uid=0;
 if(!strcmp(argv[1],"unblock")){
  if(argc==3&&parse_uid(argv[2],&uid)){fprintf(stderr,"Invalid UID.\n");return 1;}
  if(unlink(PIN)&&errno!=ENOENT){perror("Unpin GPU policy");return 1;}
  if(unlink(MARK)&&errno!=ENOENT){perror("Remove policy marker");return 1;} puts("NVIDIA device access enabled");return 0;
 }
 if(strcmp(argv[1],"block")){return 1;}
 if(argc==3){
  if(parse_uid(argv[2],&uid)){fprintf(stderr,"Invalid UID.\n");return 1;}
 }else{
  if(parse_uid(getenv("PKEXEC_UID"),&uid)){fprintf(stderr,"Blocking requires a target UID.\n");return 1;}
 }
 if(!access(PIN,F_OK)){puts("NVIDIA already blocked");return 0;}
 if(!access(MARK,F_OK)){fprintf(stderr,"Stale GPU policy marker; unblock first.\n");return 1;}
 int m1,m2,i1,i2;
 if(node("/dev/dri/by-path/pci-0000:00:02.0-card",&m1,&i1)||node("/dev/dri/by-path/pci-0000:00:02.0-render",&m2,&i2)||m1!=226||m2!=226){fprintf(stderr,"Cannot identify both Intel DRM nodes; refusing.\n");return 1;}
 int denies[32]={195},nd=1;
 /* Device cgroup context: low 16 bits of access_type indicate character vs block. */
 add(INS(BPF_LDX|BPF_MEM|BPF_W,BPF_REG_2,BPF_REG_1,0,0));
 add(INS(BPF_ALU64|BPF_AND|BPF_K,BPF_REG_2,0,0,0xffff));
 int char_jump=jump(BPF_REG_2,BPF_DEVCG_DEV_CHAR);result(1);target(char_jump,n);
 add(INS(BPF_LDX|BPF_MEM|BPF_W,BPF_REG_2,BPF_REG_1,4,0));
 int drm=jump(BPF_REG_2,226),d[32];for(int j=0;j<nd;j++)d[j]=jump(BPF_REG_2,denies[j]);
 result(1);target(drm,n);
 add(INS(BPF_LDX|BPF_MEM|BPF_W,BPF_REG_2,BPF_REG_1,8,0));
 int a=jump(BPF_REG_2,i1),b=jump(BPF_REG_2,i2);int deny=n;result(0);int allow=n;result(1);
 for(int j=0;j<nd;j++) target(d[j],deny);
 target(a,allow);target(b,allow);
 char log[65536]={0};struct bpf_prog_load_opts opts={.sz=sizeof(opts),.log_buf=log,.log_size=sizeof(log),.log_level=1};
 int prog=bpf_prog_load(BPF_PROG_TYPE_CGROUP_DEVICE,"surface_gpu","GPL",p,n,&opts);
 if(prog<0){fprintf(stderr,"BPF load failed: %s\n%s\n",strerror(errno),log);return 1;}
 char cgpath[128];
 int cglen=snprintf(cgpath,sizeof(cgpath),CGROUP_FMT,(unsigned)uid);
 if(cglen<0||(size_t)cglen>=sizeof(cgpath)){fprintf(stderr,"User cgroup path too long.\n");close(prog);return 1;}
 int cg=open(cgpath,O_DIRECTORY|O_RDONLY|O_CLOEXEC);if(cg<0){perror("User cgroup");close(prog);return 1;}
 int link=bpf_link_create(prog,cg,BPF_CGROUP_DEVICE,NULL);if(link<0){perror("Attach GPU device policy");close(cg);close(prog);return 1;}
 if(bpf_obj_pin(link,PIN)){perror("Pin GPU device policy");close(link);close(cg);close(prog);return 1;}
 int marker=open(MARK,O_WRONLY|O_CREAT|O_EXCL|O_CLOEXEC,0644);
 if(marker<0){perror("Create GPU policy marker");unlink(PIN);close(link);close(cg);close(prog);return 1;}
 close(marker);close(link);close(cg);close(prog);puts("NVIDIA device access blocked for desktop user");return 0;
}
