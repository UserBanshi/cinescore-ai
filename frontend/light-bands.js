window.LightBands = (() => {
  const vertex = `#version 300 es
  void main(){
    vec2 uv=vec2(float((gl_VertexID<<1)&2),float(gl_VertexID&2));
    gl_Position=vec4(uv*2.-1.,0.,1.);
  }`;
  const fragment = `#version 300 es
  precision highp float;
  uniform vec2 size, pointer;
  uniform float t, bend, pulse;
  out vec4 pixel;
  float sq(float a){return a*a;}
  vec3 ribbon(vec2 p,float base,float a,float k,float v,float twist,float width,float seed,vec3 c,vec3 e){
    float x=p.x;
    float y=base-.22*x+a*(sin(k*x+v*t+seed)+.45*sin(2.3*k*x-.7*v*t+1.7*seed));
    y+=(pointer.y-y)*exp(-sq((x-pointer.x)/.5))*bend*.55;
    float face=abs(cos(twist*x+.35*t+seed)), w=width*(.08+.92*face);
    float d=abs(p.y-y), aa=1.5/size.y;
    float body=(1.-smoothstep(w-aa,w+aa,d))*(.1+.5*sq(face));
    float edge=1.6*(1.-face)*exp(-sq((d-w)/aa));
    float core=face*.8*exp(-sq(d/(.16*w+aa)));
    float glow=.09*exp(-d/(1.1*w+.006));
    float flash=exp(-sq(7.*(x-pulse)))*(.4+face)*(1.-smoothstep(.84*w,1.6*w,d));
    return mix(c,e,.5+.5*sin(3.1*x+.31*t+seed))*(body+edge+core+glow)+flash;
  }
  void main(){
    vec2 uv=gl_FragCoord.xy/size;
    uv.y=1.-uv.y;
    float aspect=size.x/size.y;
    vec2 p=vec2(uv.x*aspect,uv.y);
    float base=.34+.11*min(aspect,2.2);
    vec3 ice=vec3(.29,.69,1.6), violet=vec3(.41,.09,1.32), blue=vec3(.065,.18,1.05), warm=vec3(1.55,1.28,1.09);
    vec3 sum=.8*ribbon(p,base,.105,3.8,.27,2.6,.036,.2,ice,warm);
    sum+=ribbon(p,base+.035,.09,4.4,.23,3.4,.026,1.3,violet,ice);
    sum+=ribbon(p,base-.035,.082,3.3,-.24,2.1,.018,3.1,blue,violet);
    sum+=ribbon(p,base,.145,3.6,.19,1.8,.012,4.8,warm,blue);
    sum+=ribbon(p,base+.018,.083,5.2,-.29,4.1,.009,2.2,ice,violet);
    sum+=vec3(.016,.012,.095)*exp(-sq((p.y-base+.22*p.x)/.22));
    sum*=(.25+.75*uv.x)*smoothstep(.06,.19,p.y)*(1.-smoothstep(.48,.64,p.y))*(1.-.8*dot(uv-.5,uv-.5));
    sum=sum*(2.51*sum+.03)/(sum*(2.43*sum+.59)+.14);
    float grain=fract(52.982*fract(dot(gl_FragCoord.xy,vec2(.06711,.00584))))-.5;
    pixel=vec4(vec3(7.,8.,20.)/255.+sum+.009*grain,1.);
  }`;
  function mount(root){
    const canvas=root.querySelector('canvas'), fallback=root.querySelector('.lb-fallback');
    const hint=root.querySelector('.lb-hint'), pause=root.querySelector('.lb-pause');
    const gl=canvas.getContext('webgl2',{alpha:false,antialias:false,depth:false,stencil:false});
    function offline(){canvas.hidden=true;if(hint)hint.hidden=true;if(pause)pause.hidden=true;fallback.hidden=false}
    if(!gl){offline();return ()=>{}}
    const program=gl.createProgram();
    try{
      for(const [kind,src] of [[gl.VERTEX_SHADER,vertex],[gl.FRAGMENT_SHADER,fragment]]){
        const shader=gl.createShader(kind);
        gl.shaderSource(shader,src);gl.compileShader(shader);
        gl.attachShader(program,shader);gl.deleteShader(shader);
        if(!gl.getShaderParameter(shader,gl.COMPILE_STATUS))throw Error(gl.getShaderInfoLog(shader));
      }
      gl.linkProgram(program);
      if(!gl.getProgramParameter(program,gl.LINK_STATUS))throw Error(gl.getProgramInfoLog(program));
    }catch(error){console.warn(error);gl.deleteProgram(program);offline();return ()=>{}}
    gl.useProgram(program);
    const loc=name=>gl.getUniformLocation(program,name);
    const [size,ptr,time,bend,light]=['size','pointer','t','bend','pulse'].map(loc);
    const motion=matchMedia('(prefers-reduced-motion: reduce)');
    let frame=0,visible=false,last=0,t=0,paused=false,interaction=-Infinity;
    let x=.5,y=.35,b=.2,tx=x,ty=y,tb=b,pulse=-2,until=0;
    const still=()=>motion.matches||paused;
    function wake(){
      if(!visible||document.hidden){cancelAnimationFrame(frame);frame=last=0;return}
      if(!frame)frame=requestAnimationFrame(draw);
    }
    function resize(){
      const w=canvas.clientWidth,h=canvas.clientHeight;
      if(!w||!h)return;
      const scale=Math.min(devicePixelRatio,2,Math.sqrt(2600000/(w*h)));
      canvas.width=Math.floor(w*scale);canvas.height=Math.floor(h*scale);
      gl.viewport(0,0,canvas.width,canvas.height);wake();
    }
    function draw(now){
      frame=0;
      const dt=last?Math.min(.06,(now-last)/1000):.016;
      last=now;
      const aspect=canvas.width/canvas.height;
      if(!still()){
        t+=dt;
        if(now-interaction>3000){tx=aspect*(.53+.28*Math.sin(.31*t));ty=.33+.17*Math.cos(.43*t);tb=.35}
        if(pulse>=-.4)pulse+=dt*1.6;
      }
      if(pulse>aspect+.4||(still()&&now>until))pulse=-2;
      const ease=1-Math.exp(-4*dt);
      x+=(tx-x)*ease;y+=(ty-y)*ease;b+=(tb-b)*ease;
      gl.uniform2f(size,canvas.width,canvas.height);gl.uniform2f(ptr,x,y);
      gl.uniform1f(time,t);gl.uniform1f(bend,b);gl.uniform1f(light,pulse);
      gl.drawArrays(gl.TRIANGLES,0,3);
      if(!still()||pulse>-2||Math.abs(tx-x)+Math.abs(ty-y)+Math.abs(tb-b)>.001)wake();
      else last=0;
    }
    const ac=new AbortController();
    const on=(target,type,fn)=>target.addEventListener(type,fn,{signal:ac.signal});
    on(root,'pointermove',e=>{
      const r=canvas.getBoundingClientRect();
      tx=(e.clientX-r.left)/r.height;ty=(e.clientY-r.top)/r.height;
      tb=.8;interaction=performance.now();wake();
    });
    on(root,'pointerleave',()=>{tb=.2;interaction=performance.now();wake()});
    on(root,'click',e=>{
      if(e.target.closest('button,a'))return;
      const r=canvas.getBoundingClientRect();
      pulse=still()?(e.clientX-r.left)/r.height:-.35;
      interaction=performance.now();until=interaction+550;wake();
    });
    function sync(){
      if(pause){
        pause.hidden=true;
        pause.textContent=paused?'Включить движение':'Остановить движение';
      }
      if(hint){
        hint.textContent='';
        hint.hidden=true;
      }
      wake();
    }
    if(pause)on(pause,'click',()=>{paused=!paused;sync()});
    on(motion,'change',sync);on(document,'visibilitychange',wake);
    const io=new IntersectionObserver(([entry])=>{visible=entry.isIntersecting;wake()});
    const ro=new ResizeObserver(resize);
    function cleanup(){visible=false;wake();io.disconnect();ro.disconnect();ac.abort();gl.deleteProgram(program)}
    on(canvas,'webglcontextlost',()=>{cleanup();offline()});
    resize();sync();io.observe(root);ro.observe(canvas);
    return cleanup;
  }
  return {mount};
})();

