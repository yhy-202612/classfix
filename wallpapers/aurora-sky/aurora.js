'use strict';

// Lively sends the dropdown value after the document has loaded.
let nativeQuality = false;
let updateQuality = () => {};
window.livelyPropertyListener = (name, value) => {
    if (name === 'resolution') {
        nativeQuality = Number(value) === 1;
        updateQuality();
    }
};

const canvas = document.getElementById('sky');
const starField = document.getElementById('stars');
const message = document.getElementById('error');
const interval = 1000 / 30;
const maxDimension = 3840;
// Lower edges in 16:9 scene coordinates, from the distant glow to the
// foreground arc. The main bend sits just right of centre.
const curtains = [
    {
        rim: [[.55,1.07],[.64,.99],[.72,.91],[.79,.84],[.88,.84],[.97,.73],[1.10,.67],[1.20,.71],[1.30,.67],[1.42,.62]],
        shape: [.28,-.028,2.1,.48], color: [1.,.18,.14], events: [2.8,12.2,20.2],
    },
    {
        rim: [[-.24,.22],[-.11,.23],[.05,.31],[.17,.37],[.31,.36],[.48,.28],[.61,.22],[.77,.22],[.87,.26],[1.02,.24]],
        shape: [.38,.035,4.4,.36], color: [.3,.12,.07], events: [6.5,17.2,21.5],
    },
    {
        rim: [[-.25,.20],[.05,.24],[.26,.29],[.46,.38],[.61,.38],[.65,.44],[.53,.52],[.39,.62],[.46,.75],[.84,.86]],
        shape: [.68,.053,2.7,.36], color: [.04,.49,.73], events: [23.8,8.3,16.8],
    },
    {
        rim: [[-.25,.25],[.05,.28],[.26,.35],[.45,.43],[.61,.424],[.655,.48],[.525,.554],[.387,.647],[.43,.768],[.87,.95]],
        shape: [.65,.087,1.1,1.], color: [0.,.49,1.], events: [22.7,6.8,15.6],
    },
];
for (const curtain of curtains) curtain.rim = Float32Array.from(curtain.rim.flat());

const vertexSource = `#version 300 es
precision highp float;
layout(location=0) in vec2 point;
uniform float time;
uniform vec2 framing, sceneCenter;
uniform vec2 rim[10];
uniform vec4 shape;
uniform vec3 color;
out vec2 uv;
out float depth;
const float TAU = 6.28318530718;

vec2 onRim(float u) {
    float k = clamp(u,0.,.999999)*9.;
    int i = int(k);
    float f = fract(k);
    vec2 a = rim[max(0,i-1)], b = rim[i], c = rim[i+1], d = rim[min(9,i+2)];
    return b + .5*f*((c-a) + f*((2.*a-5.*b+4.*c-d) + f*(-a+3.*b-3.*c+d)));
}

void main() {
    float u = point.x;
    float h = point.y*1.45 - .30;
    float rise = max(0.,h);
    float t = time*TAU/24.;
    float seed = shape.z;
    vec2 base = onRim(u);
    float bend = sin(11.9*u - t + seed);
    float ripple = sin(32.*u - t*2. + .52*bend + seed);
    float focusDistance = (u-color.y)*3.6;
    float focus = exp(-focusDistance*focusDistance);
    float stretch = shape.x*(.49+.43*focus+.16*sin(19.*u+seed)+.074*ripple);
    float curvature = .077*sin(10.*u + seed) + .019*bend;
    float lean = shape.y + .085*focus + .054*sin(u*10.+seed);
    float fold = .012*sin(24.*u+seed) + .005*sin(57.*u+seed);
    // The field line direction varies across the view, with the brightest
    // section opening out toward the magnetic zenith above the bend.
    vec2 p = base + vec2(.010*bend + .0039*ripple+fold,
                         .009*bend + .0034*ripple);
    p += vec2(rise*(lean + rise*curvature - .20*rise*rise*focus), -h*stretch);
    uv = vec2(u,h);
    depth = focus;
    p = (p-sceneCenter)/framing + .5;
    gl_Position = vec4(p.x*2.-1.,1.-p.y*2.,0.,1.);
}`;

const fragmentSource = `#version 300 es
precision highp float;
in vec2 uv;
in float depth;
uniform sampler2D grain;
uniform float time;
uniform vec3 color, events;
uniform vec4 shape;
uniform vec2 projectedSize;
out vec4 pixel;
const float TAU = 6.28318530718;

float bell(float x) { return exp(-x*x); }

// Each brightening travels along the lower rim, ramps up, then leaves a
// dimmer trailing region. Offsetting successive bursts makes the pauses
// between them as noticeable as the fast sections.
vec2 surge(float u, float stamp, float origin, float speed, float width) {
    float age = mod(time-stamp+24.,24.);
    float signedDistance = (u-origin-age*speed)*sign(speed);
    float life = smoothstep(.0,.85,age)*(1.-smoothstep(3.7,7.2,age));
    float profile = bell(signedDistance/(signedDistance>0. ? width : width*2.55));
    return life*vec2(profile, bell((signedDistance+.064)/.14));
}

void main() {
    float u = uv.x;
    float h = uv.y;
    float rise = max(0.,h);
    float t = time*TAU/24.;
    float seed = shape.z;
    float accent = color.x;
    vec2 activity = surge(u,events.x,.12,.066,.050)
                  + surge(u,events.y,.76,-.079,.044)*.83
                  + surge(u,events.z,.30,.084,.072)*.86;
    // Long rays have unique ignition heights and gaps. Their brightness is
    // carried upwards along the ray; the ray's position changes very little.
    float rayU = u + .0024*sin(81.*u + h*3.9) + .0016*sin(173.*u - h*4.3 + seed);
    vec3 thread = texture(grain,vec2(rayU*6.3+seed,.18+h*.14)).rgb;
    vec3 clump = texture(grain,vec2(u*.78+seed,.22+h*.16)).rgb;
    float needle = smoothstep(.44,.97,thread.b*.80 + thread.r*.34);
    float cluster = smoothstep(.25,.86,thread.r*.70 + clump.g*.42);
    float gaps = smoothstep(.18,.57,clump.r + .60*activity.x);
    float ignition = pow(.5+.5*sin(TAU*(2.*u-2.6*h) + 3.*t + thread.g*3.6 + seed),5.);
    float threshold = .39 + .56*clump.g + .32*thread.g + .34*activity.y;
    float tail = 1.-smoothstep(.26,1.05,rise/threshold);
    float bottom = -.014 + .043*(thread.g-.48) + .065*(clump.r-.52)
                   + .022*sin(50.*u+seed-t);
    float sheath = bell((h-bottom)/(.071+.026*clump.g));
    float core = bell((h-bottom)/(.017+.018*clump.r));
    float filament = smoothstep(-.06,.08,h)*tail*exp(-1.72*rise);
    float rayEnergy = .24 + cluster*.60 + needle*(.38+.78*ignition);
    float stream = filament*rayEnergy*(.82 + activity.y*(.91+.26*ignition));
    vec3 green = mix(vec3(.12,.89,.39),vec3(.87,.19,.51),accent);
    vec3 halo = mix(vec3(.042,.57,.71),vec3(.39,.16,.69),accent);
    vec3 upper = mix(vec3(.22,.13,.47),vec3(.27,.14,.53),accent);
    float altitude = rise + .19*(clump.g-.5) + .08*(thread.g-.5);
    vec3 tint = mix(green,halo,smoothstep(.07,.51,altitude));
    tint = mix(tint,upper,.72*smoothstep(.35,.84,altitude));
    vec3 pale = mix(vec3(.81,1.,.56),vec3(1.,.43,.70),accent);
    float focus = mix(.54,.34 + .95*depth*depth,color.z);
    float flicker = .68 + .38*clump.g + activity.x * .55;
    float coreGaps = .18 + .82*smoothstep(.28,.83,.58*clump.r + .46*thread.r + .32*activity.x);
    vec3 radiance = tint*(stream*1.14 + sheath*(.30+.22*activity.y))
                  + pale*core*coreGaps*(.35+.55*cluster+.42*needle) * (.69 + .61*activity.x);
    float edge = smoothstep(.0,.15,u)*(1.-smoothstep(.77,1.,u));
    float compression = dot(abs(vec2(dFdx(u),dFdy(u))),projectedSize);
    radiance *= (1.-.98*smoothstep(4.8,16.,compression)) * smoothstep(-.30,-.07,h)
              * edge * shape.w * focus * flicker * (.61+.39*gaps);
    radiance /= 1. + .33*max(max(radiance.r,radiance.g),radiance.b);
    pixel = vec4(radiance,max(max(radiance.r,radiance.g),radiance.b));
}`;

const opticsVertex = `#version 300 es
precision highp float;
layout(location=0) in vec2 point;
uniform vec2 framing, sceneCenter;
out vec2 screenUV, sceneUV;
void main() {
    gl_Position = vec4(point*2.-1.,0.,1.);
    screenUV = point;
    sceneUV = (vec2(point.x,1.-point.y)-.5)*framing + sceneCenter;
}`;

const opticsFragment = `#version 300 es
precision highp float;
in vec2 screenUV, sceneUV;
uniform sampler2D curtainLight;
uniform vec2 diffusion;
out vec4 pixel;
void main() {
    vec3 light = texture(curtainLight,screenUV).rgb*.60;
    for (int y=-1; y<=1; y++) {
        for (int x=-1; x<=1; x++) {
            vec2 offset = vec2(float(x),float(y))*diffusion;
            light += texture(curtainLight,screenUV+offset).rgb*.043;
        }
    }
    vec2 scatter = diffusion*6.;
    vec3 bloom = texture(curtainLight,screenUV+vec2(scatter.x,0.)).rgb
               + texture(curtainLight,screenUV-vec2(scatter.x,0.)).rgb
               + texture(curtainLight,screenUV+vec2(0.,scatter.y)).rgb
               + texture(curtainLight,screenUV-vec2(0.,scatter.y)).rgb;
    light += bloom*.023;
    vec2 dome = (sceneUV-vec2(.33,.88))*vec2(1.75,3.1);
    vec3 airglow = vec3(.015,.040,.050)*exp(-dot(dome,dome));
    vec2 upper = (sceneUV-vec2(.13,.04))*vec2(2.4,4.1);
    airglow += vec3(.022,.031,.069)*exp(-dot(upper,upper));
    light += airglow*(1.-light);
    pixel = vec4(light,max(max(light.r,light.g),light.b));
}`;

function compile(gl, type, source) {
    const shader = gl.createShader(type);
    gl.shaderSource(shader, source);
    gl.compileShader(shader);
    if (!gl.getShaderParameter(shader, gl.COMPILE_STATUS)) throw Error(gl.getShaderInfoLog(shader));
    return shader;
}

function grid(gl, cols, rows) {
    const vertices = [], triangles = [];
    for (let y=0; y<=rows; y++) {
        for (let x=0; x<=cols; x++) {
            vertices.push(x/cols, y/rows);
            if (x && y) {
                const i = y*(cols+1)+x;
                triangles.push(i-cols-2,i-cols-1,i, i-cols-2,i,i-1);
            }
        }
    }
    const vao = gl.createVertexArray();
    gl.bindVertexArray(vao);
    gl.bindBuffer(gl.ARRAY_BUFFER, gl.createBuffer());
    gl.bufferData(gl.ARRAY_BUFFER, new Float32Array(vertices), gl.STATIC_DRAW);
    gl.enableVertexAttribArray(0);
    gl.vertexAttribPointer(0, 2, gl.FLOAT, false, 0, 0);
    gl.bindBuffer(gl.ELEMENT_ARRAY_BUFFER, gl.createBuffer());
    gl.bufferData(gl.ELEMENT_ARRAY_BUFFER, new Uint16Array(triangles), gl.STATIC_DRAW);
    return {vao, count: triangles.length};
}

// Two-dimensional tileable noise with a long correlation along the rays.
// Generated once, with mipmaps to avoid fine-line shimmer when scaled down.
function makeGrain(gl) {
    let seed = 92821;
    const size = 256;
    const layers = [[128,4],[64,8],[256,2]].map(([w,h]) => {
        const values = Float32Array.from({length:w*h}, () => {
            seed = (Math.imul(seed,1664525)+1013904223) >>> 0;
            return seed / 4294967296;
        });
        return {w,h,values};
    });
    const pixels = new Uint8Array(size * size * 3);
    const smooth = t => t*t*(3-2*t);
    for (let y=0; y<size; y++) {
        for (let x=0; x<size; x++) {
            layers.forEach(({w,h,values},c) => {
                const px=x*w/size, py=y*h/size;
                const a=Math.floor(px), b=Math.floor(py);
                const i=smooth(px-a), j=smooth(py-b);
                const n=values[b*w+a], m=values[b*w+(a+1)%w];
                const o=values[((b+1)%h)*w+a], p=values[((b+1)%h)*w+(a+1)%w];
                pixels[(y*size+x)*3+c]=Math.round(255*((n+(m-n)*i)*(1-j)+(o+(p-o)*i)*j));
            });
        }
    }
    gl.bindTexture(gl.TEXTURE_2D,gl.createTexture());
    gl.texImage2D(gl.TEXTURE_2D,0,gl.RGB8,size,size,0,gl.RGB,gl.UNSIGNED_BYTE,pixels);
    gl.texParameteri(gl.TEXTURE_2D,gl.TEXTURE_MIN_FILTER,gl.LINEAR_MIPMAP_LINEAR);
    gl.texParameteri(gl.TEXTURE_2D,gl.TEXTURE_MAG_FILTER,gl.LINEAR);
    gl.generateMipmap(gl.TEXTURE_2D);
}

function createProgram(gl,vertex,fragment) {
    const program = gl.createProgram();
    for (const [type, source] of [[gl.VERTEX_SHADER,vertex],[gl.FRAGMENT_SHADER,fragment]]) {
        const shader = compile(gl,type,source);
        gl.attachShader(program,shader);
        gl.deleteShader(shader);
    }
    gl.linkProgram(program);
    if (!gl.getProgramParameter(program,gl.LINK_STATUS)) throw Error(gl.getProgramInfoLog(program));
    return program;
}

function createScene(gl) {
    const program = createProgram(gl,vertexSource,fragmentSource);
    const optics = createProgram(gl,opticsVertex,opticsFragment);
    const positions = grid(gl, 320, 24);
    const screen = grid(gl, 1, 1);
    const uniforms = {};
    for (const name of ['time','framing','sceneCenter','rim[0]','shape','color','events','projectedSize']) {
        uniforms[name] = gl.getUniformLocation(program,name);
    }
    const opticsFraming = gl.getUniformLocation(optics,'framing');
    const opticsCenter = gl.getUniformLocation(optics,'sceneCenter');
    const diffusion = gl.getUniformLocation(optics,'diffusion');
    const curtainTarget = gl.createFramebuffer();
    const curtainLight = gl.createTexture();
    gl.activeTexture(gl.TEXTURE1);
    gl.bindTexture(gl.TEXTURE_2D,curtainLight);
    gl.texParameteri(gl.TEXTURE_2D,gl.TEXTURE_MIN_FILTER,gl.LINEAR);
    gl.texParameteri(gl.TEXTURE_2D,gl.TEXTURE_MAG_FILTER,gl.LINEAR);
    gl.texParameteri(gl.TEXTURE_2D,gl.TEXTURE_WRAP_S,gl.CLAMP_TO_EDGE);
    gl.texParameteri(gl.TEXTURE_2D,gl.TEXTURE_WRAP_T,gl.CLAMP_TO_EDGE);
    gl.bindFramebuffer(gl.FRAMEBUFFER,curtainTarget);
    gl.framebufferTexture2D(gl.FRAMEBUFFER,gl.COLOR_ATTACHMENT0,gl.TEXTURE_2D,curtainLight,0);
    gl.useProgram(optics);
    gl.uniform1i(gl.getUniformLocation(optics,'curtainLight'),1);
    gl.bindFramebuffer(gl.FRAMEBUFFER,null);
    gl.activeTexture(gl.TEXTURE0);
    makeGrain(gl);
    gl.enable(gl.BLEND);
    gl.blendFunc(gl.ONE_MINUS_DST_COLOR,gl.ONE);
    let lightWidth, lightHeight;
    return {
        size(width,height,aspect) {
            canvas.width = width;
            canvas.height = height;
            lightWidth = Math.max(1,Math.round(width*.75));
            lightHeight = Math.max(1,Math.round(height*.75));
            gl.activeTexture(gl.TEXTURE1);
            gl.texImage2D(gl.TEXTURE_2D,0,gl.RGBA8,lightWidth,lightHeight,0,gl.RGBA,gl.UNSIGNED_BYTE,null);
            gl.activeTexture(gl.TEXTURE0);
            const fx = Math.min(1, Math.pow(aspect/(16/9),0.61));
            const fy = Math.min(1, (16/9)/aspect);
            const centerX = .5 + .052*(1.-fx);
            starField.style.transform = 'scale(' + 1/fx + ',' + 1/fy + ')';
            gl.useProgram(optics);
            gl.uniform2f(opticsFraming,fx,fy);
            gl.uniform2f(opticsCenter,centerX,.5);
            gl.uniform2f(diffusion,.0031/fx,.0055/fy);
            gl.useProgram(program);
            gl.uniform2f(uniforms.framing,fx,fy);
            gl.uniform2f(uniforms.sceneCenter,centerX,.5);
            gl.uniform2f(uniforms.projectedSize,lightWidth*fx,lightHeight*fy);
        },
        draw(seconds) {
            gl.bindFramebuffer(gl.FRAMEBUFFER,curtainTarget);
            gl.viewport(0,0,lightWidth,lightHeight);
            gl.clear(gl.COLOR_BUFFER_BIT);
            gl.useProgram(program);
            gl.uniform1f(uniforms.time,seconds % 24);
            gl.bindVertexArray(positions.vao);
            for (const curtain of curtains) {
                gl.uniform2fv(uniforms['rim[0]'],curtain.rim);
                gl.uniform4fv(uniforms.shape,curtain.shape);
                gl.uniform3fv(uniforms.color,curtain.color);
                gl.uniform3fv(uniforms.events,curtain.events);
                gl.drawElements(gl.TRIANGLES,positions.count,gl.UNSIGNED_SHORT,0);
            }
            gl.bindFramebuffer(gl.FRAMEBUFFER,null);
            gl.viewport(0,0,canvas.width,canvas.height);
            gl.clear(gl.COLOR_BUFFER_BIT);
            gl.useProgram(optics);
            gl.bindVertexArray(screen.vao);
            gl.drawElements(gl.TRIANGLES,screen.count,gl.UNSIGNED_SHORT,0);
        }
    };
}

async function start() {
    const gl = canvas.getContext('webgl2',{alpha:true, premultipliedAlpha:true, antialias:false,
        stencil:false, depth:false, powerPreference:'low-power'});
    if (!gl) throw Error('WebGL 2 unavailable');
    let scene, pending = 0, last = null, due = 0, seconds = 0, slowSamples = 0;
    let effectScale = 1;
    const gpu = gl.getExtension('WEBGL_debug_renderer_info');
    const software = gpu && /swiftshader|llvmpipe|software|basic render|warp/i.test(gl.getParameter(gpu.UNMASKED_RENDERER_WEBGL));
    function resize() {
        const longSide = Math.max(innerWidth,innerHeight);
        const dpr = window.devicePixelRatio || 1;
        const native = Math.min(dpr,maxDimension/longSide,2160/Math.min(innerWidth,innerHeight));
        let scale = native;
        if (!nativeQuality) {
            const effectLimit = software ? 1280 : maxDimension;
            scale = Math.min(native,effectLimit/longSide)*effectScale;
        }
        const width = Math.max(1,Math.round(innerWidth*scale));
        const height = Math.max(1,Math.round(innerHeight*scale));
        scene.size(width,height,innerWidth/innerHeight);
    }
    function frame(now) {
        pending = 0;
        if (document.hidden || gl.isContextLost()) return;
        if (now + 0.6 >= due) {
            const delta = last === null ? 0 : now-last;
            seconds += Math.min(delta/1000,0.20);
            last = now;
            const late = Math.max(0,now-due);
            due = now + interval - (late % interval);
            if (!nativeQuality && delta > 40) slowSamples++;
            else slowSamples = Math.max(0,slowSamples-1);
            if (slowSamples >= 18 && effectScale > 0.48) {
                effectScale = Math.max(0.48,effectScale*0.8);
                slowSamples = 0;
                resize();
            }
            scene.draw(seconds);
        }
        pending = requestAnimationFrame(frame);
    }
    function stop() {
        cancelAnimationFrame(pending);
        pending = 0;
        last = null;
        due = 0;
        slowSamples = 0;
    }
    function resume() {
        if (!pending && !document.hidden && !gl.isContextLost()) pending = requestAnimationFrame(frame);
    }
    function initialise() {
        scene = createScene(gl);
        resize();
        resume();
    }
    updateQuality = () => {
        effectScale = 1;
        slowSamples = 0;
        if (scene && !gl.isContextLost()) resize();
    };
    window.addEventListener('resize',updateQuality);
    canvas.addEventListener('webglcontextlost',event => {event.preventDefault(); stop();});
    canvas.addEventListener('webglcontextrestored',initialise);
    document.addEventListener('visibilitychange',() => document.hidden ? stop() : resume());
    initialise();
}

start().catch(error => {
    console.error(error);
    message.textContent = '请在支持 WebGL 2 的 Lively Wallpaper 或浏览器中开启图形加速。';
    message.hidden = false;
});
