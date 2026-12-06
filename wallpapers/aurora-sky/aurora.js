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
const cycle = 28;
// Each arc defines the base of a stationary set of projected field lines.
// Motion is carried by the emission along those lines.
const curtains = [
    { rim: [[-.30,.82],[.00,.73],[.25,.68],[.47,.55],[.57,.37],[.42,.16]], shape: [.49,-.15,.90,.72], color: [0,.68,.12,.52], motion: [4.2,-.043,.94,.70] },
    { rim: [[-.16,1.06],[.08,.88],[.31,.83],[.55,.72],[.68,.56],[.59,.36]], shape: [.44,-.17,2.10,.86], color: [.04,.86,-.31,.50], motion: [1.5,-.047,1.03,1.] },
    { rim: [[.47,.98],[.59,.94],[.71,.86],[.77,.89],[.89,.74],[1.12,.85]], shape: [.38,-.04,4.27,.61], color: [1,.54,.82,.48], motion: [13,.028,.18,.51] },
    { rim: [[-.13,.48],[.04,.42],[.20,.33],[.33,.25],[.46,.12],[.65,.03]], shape: [.43,-.085,3.15,.64], color: [.15,.49,.44,.37], motion: [19,.038,.10,.43] },
    { rim: [[-.09,.99],[.14,.91],[.30,.85],[.46,.75],[.57,.64],[.68,.43]], shape: [.48,-.13,5.16,.48], color: [.08,.62,.11,0], motion: [9.6,-.047,.82,.62] },
];

for (const curtain of curtains) curtain.rim = Float32Array.from(curtain.rim.flat());

// One event has a short leading front, a longer green wake, and a quiet
// interval. Each arc starts at a different position and time.
const eventSource = `
const float CYCLE = ${cycle}.;
float bell(float x) { return exp(-x*x); }
float eventAge(float time, float start) { return mod(time-start+CYCLE,CYCLE); }
float eventLife(float age) {
    return smoothstep(.45,3.4,age)*(1.-smoothstep(16.8,23.6,age));
}
float frontPosition(float age, vec4 motion) {
    return motion.z + motion.y*(age-.0045*(age-7.)*(age-7.));
}
`;

const vertexSource = `#version 300 es
precision highp float;
layout(location=0) in vec2 point;
uniform float time;
uniform vec2 framing;
uniform vec2 rim[6];
uniform vec4 shape, motion;
out vec2 uv;
out vec3 emission;
${eventSource}

vec2 onRim(float u) {
    float k = clamp(u, 0., .999999)*5.;
    int i = int(k);
    float f = fract(k);
    vec2 a = rim[max(0,i-1)], b = rim[i], c = rim[i+1], d = rim[min(5,i+2)];
    return .5*((2.*b)+(-a+c)*f+(2.*a-5.*b+4.*c-d)*f*f+(-a+3.*b-3.*c+d)*f*f*f);
}

void main() {
    float u = point.x;
    float h = point.y * 1.77 - .43;
    float rise = max(0., h);
    float age = eventAge(time,motion.x);
    float activity = eventLife(age)*motion.w;
    vec2 base = onRim(u);
    float seed = shape.z;
    float distance = (u-frontPosition(age,motion))*sign(motion.y);
    float detail = .004*sin(26.*u+seed) + .003*sin(47.*u+seed);
    float height = shape.x*(.90+.13*sin(16.2*u+seed));
    float lean = shape.y+.065*sin(9.4*u+seed);
    float x = base.x + detail + rise*lean + .025*rise*rise*sin(12.*u+seed);
    float y = base.y + detail - h*height;
    float opacity = smoothstep(.0,.18,u) * (1.-smoothstep(.77,1.,u));
    emission = vec3(distance,activity,opacity);
    uv = vec2(u, h);
    vec2 p = ((vec2(x,y)-.5) / framing) + .5;
    gl_Position = vec4(p.x*2.-1., 1.-p.y*2., 0., 1.);
}`;

const fragmentSource = `#version 300 es
precision highp float;
in vec2 uv;
in vec3 emission;
uniform sampler2D grain;
uniform vec4 color;
uniform vec4 shape;
uniform vec2 projectedSize;
out vec4 pixel;

void main() {
    float u = uv.x;
    float h = uv.y;
    float rise = max(h,0.);
    float distance = emission.x;
    float activity = emission.y;
    vec3 ray = texture(grain,vec2(5.25*u+shape.z,.11+rise*.10)).rgb;
    vec3 cloud = texture(grain,vec2(u*.82+shape.z,h*.32)).rgb;
    // Closely spaced rays respond with slightly different delays and intensities.
    float delay = .041*(ray.g-.5)+.027*(cloud.r-.5);
    float frontDistance = (distance-.019+delay)/(.032+.018*cloud.g);
    float front = activity*exp(-frontDistance*frontDistance);
    float wakeWidth = distance < -.060 ? .188 : .056;
    float wakeDistance = (distance+.060+delay*.58)/wakeWidth;
    float wake = activity*exp(-wakeDistance*wakeDistance);
    float needles = smoothstep(.44,.96,.56*ray.b+.56*ray.r);
    float rays = .26 + .64*ray.r + .16*ray.g + .56*needles;
    float outburst = front*smoothstep(.23,.73,ray.r*.65+cloud.g*.47);
    float structure = smoothstep(.08,.87,cloud.r+.14*ray.g+.26*wake);
    float height = .33+.54*cloud.g+.34*ray.g+.43*outburst;
    float fade = 1. - smoothstep(.18,1.12,rise/height);
    float lower = smoothstep(-.079,.035,h);
    float rimAltitude = .020 + .047*(cloud.g-.48) + .030*(ray.r-.48);
    float rimDistance = (h-rimAltitude)/(.036+.039*cloud.r);
    float skirtDistance = (h+.025)/(.13+.12*cloud.g);
    float edge = exp(-rimDistance*rimDistance);
    float skirt = exp(-skirtDistance*skirtDistance);
    float vein = edge*(.21+.79*structure)*(.23+.45*ray.r+.29*outburst);
    float shaft = lower*fade*exp(-1.72*rise)*rays*(.26+.74*structure);
    vec3 foot = mix(vec3(.23,.97,.43),vec3(.90,.26,.62),color.x);
    vec3 mid = mix(vec3(.048,.66,.74),vec3(.47,.18,.65),color.x);
    vec3 tint = mix(foot,mid,smoothstep(.068,.48,rise+color.z*.10));
    tint = mix(tint,vec3(.32,.16,.42),.25*smoothstep(.40,.94,rise));
    vec3 pearl = mix(foot,vec3(.77,1.,.74),.49*(1.-.61*color.x));
    float promptAltitude = (h+.045)/(.023+.017*ray.g);
    float promptLight = exp(-promptAltitude*promptAltitude)*outburst*outburst*(.31+.69*ray.r);
    vec3 radiance = (tint*(.83*shaft+.15*skirt) + pearl*vein)
                 * (color.w+1.14*wake+1.32*outburst)
                 + vec3(.50,.22,.48)*promptLight*.30*(1.-.65*color.x);
    // A sheet viewed edge on collapses abruptly in screen space. Attenuate
    // the compressed area to give the projected fold a soft silhouette.
    float compression = dot(abs(vec2(dFdx(u),dFdy(u))),projectedSize);
    radiance *= 1.-smoothstep(8.,30.,compression);
    radiance *= emission.z * color.y * shape.w;
    radiance *= smoothstep(-.43,-.16,h) * (1.-smoothstep(1.1,1.34,h));
    radiance /= 1.+.31*max(max(radiance.r,radiance.g),radiance.b);
    pixel = vec4(radiance,max(max(radiance.r,radiance.g),radiance.b));
}`;

// The light plates supply the broad washes behind the individual rays.
// The same scene coordinates are sampled throughout the cycle.
const veilVertex = `#version 300 es
precision highp float;
layout(location=0) in vec2 point;
uniform vec2 framing;
out vec2 screenUV, sceneUV;
void main() {
    gl_Position = vec4(point*2.-1.,0.,1.);
    screenUV = point;
    sceneUV = (vec2(point.x,1.-point.y)-.5)*framing+.5;
}`;
const veilFragment = `#version 300 es
precision highp float;
in vec2 screenUV, sceneUV;
uniform sampler2D nearLight, farLight, curtainLight;
uniform vec2 diffusion;
uniform float time;
out vec4 pixel;
${eventSource}

void main() {
    vec2 plateUV = (sceneUV-.5)*.92+.5;
    float age = eventAge(time,1.5);
    float progress = smoothstep(0.,19.8,age);
    vec2 center = vec2(.653-.55*progress,.55+.34*progress-.04*sin(progress*3.141593));
    vec2 shift = sceneUV-center;
    float glow = eventLife(age)*bell((shift.x-.056)/.174)*bell((shift.y+.059)/.153);
    vec3 near = texture(nearLight,plateUV,.65).rgb;
    // The active area adds green light to the existing texture.
    vec3 light = near*.44 + near.g*vec3(.16,.94,.43)*(.36*glow);
    float farAge = eventAge(time,13.);
    float farPulse = eventLife(farAge)*bell((sceneUV.x-.63-farAge*.014)/.145);
    light += texture(farLight,plateUV).rgb*(.32+.17*farPulse);
    // Mix a crisp core with nearby light scattered into the surrounding air.
    vec3 curtain = texture(curtainLight,screenUV).rgb*.32;
    for (int i=0; i<8; i++) {
        float angle = float(i)*.785398;
        vec2 offset = vec2(cos(angle),sin(angle))*diffusion;
        curtain += texture(curtainLight,screenUV+offset).rgb*.085;
    }
    light += curtain*(1.-light);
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

function loadPlate(gl,image,unit) {
    gl.activeTexture(gl.TEXTURE0+unit);
    gl.bindTexture(gl.TEXTURE_2D,gl.createTexture());
    gl.texImage2D(gl.TEXTURE_2D,0,gl.RGB,gl.RGB,gl.UNSIGNED_BYTE,image);
    gl.texParameteri(gl.TEXTURE_2D,gl.TEXTURE_MIN_FILTER,gl.LINEAR_MIPMAP_LINEAR);
    gl.texParameteri(gl.TEXTURE_2D,gl.TEXTURE_MAG_FILTER,gl.LINEAR);
    gl.texParameteri(gl.TEXTURE_2D,gl.TEXTURE_WRAP_S,gl.CLAMP_TO_EDGE);
    gl.texParameteri(gl.TEXTURE_2D,gl.TEXTURE_WRAP_T,gl.CLAMP_TO_EDGE);
    gl.generateMipmap(gl.TEXTURE_2D);
}

function createScene(gl,images) {
    const program = createProgram(gl,vertexSource,fragmentSource);
    const veil = createProgram(gl,veilVertex,veilFragment);
    const positions = grid(gl, 192, 20);
    const veilPositions = grid(gl, 1, 1);
    const uniforms = {};
    for (const name of ['time','framing','rim[0]','shape','color','motion','projectedSize']) {
        uniforms[name] = gl.getUniformLocation(program,name);
    }
    const veilTime = gl.getUniformLocation(veil,'time');
    const veilFraming = gl.getUniformLocation(veil,'framing');
    const diffusion = gl.getUniformLocation(veil,'diffusion');
    const curtainTarget = gl.createFramebuffer();
    const curtainLight = gl.createTexture();
    gl.useProgram(veil);
    images.forEach((image,index) => {
        loadPlate(gl,image,index+1);
        gl.uniform1i(gl.getUniformLocation(veil,index ? 'farLight' : 'nearLight'),index+1);
    });
    gl.activeTexture(gl.TEXTURE3);
    gl.bindTexture(gl.TEXTURE_2D,curtainLight);
    gl.texParameteri(gl.TEXTURE_2D,gl.TEXTURE_MIN_FILTER,gl.LINEAR);
    gl.texParameteri(gl.TEXTURE_2D,gl.TEXTURE_MAG_FILTER,gl.LINEAR);
    gl.texParameteri(gl.TEXTURE_2D,gl.TEXTURE_WRAP_S,gl.CLAMP_TO_EDGE);
    gl.texParameteri(gl.TEXTURE_2D,gl.TEXTURE_WRAP_T,gl.CLAMP_TO_EDGE);
    gl.bindFramebuffer(gl.FRAMEBUFFER,curtainTarget);
    gl.framebufferTexture2D(gl.FRAMEBUFFER,gl.COLOR_ATTACHMENT0,gl.TEXTURE_2D,curtainLight,0);
    gl.uniform1i(gl.getUniformLocation(veil,'curtainLight'),3);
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
            gl.activeTexture(gl.TEXTURE3);
            gl.texImage2D(gl.TEXTURE_2D,0,gl.RGBA8,lightWidth,lightHeight,0,gl.RGBA,gl.UNSIGNED_BYTE,null);
            gl.activeTexture(gl.TEXTURE0);
            const fx = Math.min(1, Math.pow(aspect/(16/9),0.61));
            const fy = Math.min(1, (16/9)/aspect);
            starField.style.transform = 'scale(' + 1/fx + ',' + 1/fy + ')';
            gl.useProgram(veil);
            gl.uniform2f(veilFraming,fx,fy);
            gl.uniform2f(diffusion,.0058/fx,.0103/fy);
            gl.useProgram(program);
            gl.uniform2f(uniforms.framing,fx,fy);
            gl.uniform2f(uniforms.projectedSize,lightWidth*fx,lightHeight*fy);
        },
        draw(seconds) {
            gl.bindFramebuffer(gl.FRAMEBUFFER,curtainTarget);
            gl.viewport(0,0,lightWidth,lightHeight);
            gl.clear(gl.COLOR_BUFFER_BIT);
            gl.useProgram(program);
            const time = seconds % cycle;
            gl.uniform1f(uniforms.time,time);
            gl.bindVertexArray(positions.vao);
            for (const curtain of curtains) {
                gl.uniform2fv(uniforms['rim[0]'],curtain.rim);
                gl.uniform4fv(uniforms.shape,curtain.shape);
                gl.uniform4fv(uniforms.color,curtain.color);
                gl.uniform4fv(uniforms.motion,curtain.motion);
                gl.drawElements(gl.TRIANGLES,positions.count,gl.UNSIGNED_SHORT,0);
            }
            gl.bindFramebuffer(gl.FRAMEBUFFER,null);
            gl.viewport(0,0,canvas.width,canvas.height);
            gl.clear(gl.COLOR_BUFFER_BIT);
            gl.useProgram(veil);
            gl.uniform1f(veilTime,time);
            gl.bindVertexArray(veilPositions.vao);
            gl.drawElements(gl.TRIANGLES,veilPositions.count,gl.UNSIGNED_SHORT,0);
        }
    };
}

async function loadImage(url) {
    const image = new Image();
    image.src = url;
    await image.decode();
    return image;
}

async function start() {
    const gl = canvas.getContext('webgl2',{alpha:true, premultipliedAlpha:true, antialias:false,
        stencil:false, depth:false, powerPreference:'low-power'});
    if (!gl) throw Error('WebGL 2 unavailable');
    const images = await Promise.all([loadImage(emissionPlates.near),loadImage(emissionPlates.far)]);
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
        scene = createScene(gl,images);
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
