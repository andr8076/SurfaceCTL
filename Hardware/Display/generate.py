import pathlib, xml.etree.ElementTree as ET
root=pathlib.Path('/usr/share/plasma-wayland-protocols')
files=['kde-output-device-v2','kde-output-management-v2']
bodies={
('kde_output_device_registry_v2','output'):'if(nout>=MAX_OUT) { overflow=1; return; } struct output *o=&outs[nout++]; o->obj=a0; o->scale=1; kde_output_device_v2_add_listener(a0,&kde_output_device_v2_callbacks,o);',
('kde_output_device_v2','name'):'snprintf(((struct output*)data)->name,128,"%s",a0);',
('kde_output_device_v2','uuid'):'snprintf(((struct output*)data)->uuid,128,"%s",a0);',
('kde_output_device_v2','enabled'):'((struct output*)data)->enabled=a0;',
('kde_output_device_v2','done'):'((struct output*)data)->done=1;',
('kde_output_device_v2','removed'):'((struct output*)data)->removed=1;',
('kde_output_device_v2','geometry'):'struct output *o=data; o->x=a0; o->y=a1; o->transform=a7;',
('kde_output_device_v2','scale'):'((struct output*)data)->scale=wl_fixed_to_double(a0);',
('kde_output_device_v2','priority'):'((struct output*)data)->priority=a0;',
('kde_output_device_v2','high_dynamic_range'):'((struct output*)data)->hdr=a0;',
('kde_output_device_v2','replication_source'):'((struct output*)data)->mirrored=!!*a0;',
('kde_output_device_v2','current_mode'):'((struct output*)data)->current=a0;',
('kde_output_device_v2','mode'):'struct output *o=data; if(o->nm>=MAX_MODE){overflow=1;return;} struct mode *m=&o->modes[o->nm++]; m->obj=a0; kde_output_device_mode_v2_add_listener(a0,&kde_output_device_mode_v2_callbacks,m);',
('kde_output_device_mode_v2','size'):'struct mode *m=data; m->w=a0; m->h=a1;',
('kde_output_device_mode_v2','refresh'):'((struct mode*)data)->rate=a0;',
('kde_output_device_mode_v2','preferred'):'((struct mode*)data)->preferred=1;',
('kde_output_device_mode_v2','removed'):'((struct mode*)data)->removed=1;',
('kde_output_configuration_v2','applied'):'result=1;',
('kde_output_configuration_v2','failed'):'result=-1;',
('kde_output_configuration_v2','failure_reason'):'fprintf(stderr,"KWin rejected candidate: %s\\n",a0);',
}
types={'int':'int32_t','uint':'uint32_t','fixed':'wl_fixed_t','string':'const char *','array':'struct wl_array *','fd':'int32_t'}
interfaces=[]
for file in files:
 for i in ET.parse(root/(file+'.xml')).getroot().findall('interface'):
  if i.findall('event'): interfaces.append(i)
with open('callbacks.h','w') as f:
 for i in interfaces: print('static const struct '+i.attrib['name']+'_listener '+i.attrib['name']+'_callbacks;',file=f)
 for i in interfaces:
  n=i.attrib['name']
  for e in i.findall('event'):
   name=e.attrib['name']; args=[]
   for j,a in enumerate(e.findall('arg')):
    t=a.attrib['type']; typ=('struct '+a.attrib['interface']+' *') if t in ('object','new_id') else types[t]
    args.append(typ+' a'+str(j))
   print('static void cb_'+n+'_'+name+'(void *data, struct '+n+' *obj'+(' , '+', '.join(args) if args else '')+') { '+bodies.get((n,name),'')+' }',file=f)
  print('static const struct '+n+'_listener '+n+'_callbacks = {',file=f)
  for e in i.findall('event'):
   name=e.attrib['name']; print('.'+name+'=cb_'+n+'_'+name+',',file=f)
  print('};',file=f)
