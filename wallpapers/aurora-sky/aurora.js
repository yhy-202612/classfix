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
// The path is the lower rim. Each row rises along a curved magnetic field
// line, and the view-dependent fold angle brightens the edge of the sheet.
const curtains = [
    { rim: [[-.30,.82],[.00,.73],[.25,.68],[.47,.55],[.57,.37],[.42,.16]], shape: [.49,-.15,.90,.79], color: [0,.67,.12] },
    { rim: [[-.16,1.06],[.08,.88],[.31,.83],[.55,.72],[.68,.56],[.59,.36]], shape: [.44,-.17,2.10,.76], color: [.08,.76,-.31] },
    { rim: [[.47,.98],[.59,.94],[.71,.86],[.77,.89],[.89,.74],[1.12,.85]], shape: [.38,-.04,4.27,.67], color: [1,.63,.82] },
    { rim: [[-.13,.48],[.04,.42],[.20,.33],[.33,.25],[.46,.12],[.65,.03]], shape: [.43,-.085,3.15,.73], color: [.20,.54,.44] },
];

for (const curtain of curtains) curtain.rim = Float32Array.from(curtain.rim.flat());

const vertexSource = `#version 300 es
precision highp float;
layout(location=0) in vec2 point;
uniform float time;
uniform vec2 framing;
uniform vec2 rim[6];
uniform vec4 shape;
out vec2 uv;
out vec4 emission;
const float TAU = 6.28318530718;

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
    float t = time * TAU / 24.;
    float seed = shape.z;
    vec2 base = onRim(u);
    float wave = sin(u*TAU*1.48 - t + seed + .54*sin(u*TAU+t));
    float ripple = sin(24.*u + .9*wave + 2.*t + seed);
    float shear = sin(12.*u - t*2. + seed + .8*wave);
    float packet = sin(t*2. - u*17.0 + seed);
    float pulse = smoothstep(.12, .97, packet) * (.69 + .31*sin(u*19.4 - t + seed));
    float height = shape.x*(.85 + .28*wave + .14*ripple + .19*pulse);
    float lean = shape.y + .15*sin(9.4*u + t + seed);
    float x = base.x + .047*wave + .023*ripple + rise*lean
                        + .079*rise*rise*shear + .028*rise*sin(19.*u + t);
    float y = base.y + .039*shear + .016*ripple - h*height;
    y -= rise*rise*.072*sin(8.*u+t+seed);
    float edge = .23 + .77*pow(.5+.5*sin(12.*u+t+seed + .67*wave),2.);
    float section = .38 + .35*sin(u*11.9 + seed + t) + .18*sin(u*26.5 - t*2. + .7*wave);
    float opacity = smoothstep(.0,.18,u) * (1.-smoothstep(.77,1.,u));
    emission = vec4(edge, pulse, clamp(section, 0., 1.), opacity);
    uv = vec2(u, h);
    vec2 p = ((vec2(x,y)-.5) / framing) + .5;
    gl_Position = vec4(p.x*2.-1., 1.-p.y*2., 0., 1.);
}`;

const fragmentSource = `#version 300 es
precision highp float;
in vec2 uv;
in vec4 emission;
uniform sampler2D grain;
uniform float time;
uniform vec3 color;
uniform vec4 shape;
uniform vec2 projectedSize;
out vec4 pixel;

void main() {
    float u = uv.x;
    float h = uv.y;
    float rise = max(h,0.);
    float t = time * 6.28318530718 / 24.;
    // Displace only within the field lines. The large folds and the tiny
    // filaments move on different time scales.
    float bent = u + .007*sin(u*32. + h*2.2 + t*2.)
                   + .0022*sin(u*102. - h*3.4 + t*3.);
    vec3 ray = texture(grain, vec2(5.25*bent+.08*sin(t),.42*rise+.13*sin(t+u*6.))).rgb;
    vec3 cloud = texture(grain, vec2(u*.79+.13*sin(t+1.1),h*.34+.071*cos(t*2.))).rgb;
    float strands = .45 + .52*ray.r + .29*ray.g + .26*ray.b*emission.y;
    float height = .65 + .42*cloud.g + .22*emission.y;
    float structure = smoothstep(.10,.89,cloud.r + .27*emission.z);
    float fade = 1. - smoothstep(.30, 1.15, rise / height);
    float lower = smoothstep(-.15,.05,h);
    float rimDistance = (h-.038)/(.051+.037*cloud.r);
    float skirtDistance = (h+.025)/(.14+.12*cloud.g);
    float edge = exp(-rimDistance*rimDistance);
    float skirt = exp(-skirtDistance*skirtDistance);
    float vein = edge * (.47 + .53*structure) * (.34 + .66*emission.x);
    float shaft = lower * fade * exp(-1.65*rise) * strands * (.25 + .75*structure);
    float top = smoothstep(.28,.79,rise);
    vec3 foot = mix(vec3(.30,1.,.46),vec3(.94,.29,.66),color.x);
    vec3 mid = mix(vec3(.060,.75,1.),vec3(.52,.22,.79),color.x);
    vec3 tip = mix(vec3(.21,.24,.74),vec3(.26,.24,.63),color.x);
    vec3 tint = mix(foot, mid, smoothstep(.035,.45,rise + color.z*.13));
    tint = mix(tint,tip,.68*top);
    vec3 pearl = mix(foot, vec3(.73,1.,.93),(.28+.31*emission.x)*(1.-.64*color.x));
    float packet = .77 + .58*emission.y;
    vec3 radiance = (tint*(.79*shaft + .19*skirt*(.50+emission.z)) +
                     pearl * vein * (.73 + .36*strands)) * packet;
    // A sheet viewed edge on collapses abruptly in screen space. Attenuate
    // the compressed area to give the projected fold a soft silhouette.
    float compression = dot(abs(vec2(dFdx(u),dFdy(u))),projectedSize);
    radiance *= 1.-smoothstep(8.,30.,compression);
    radiance *= emission.w * color.y * shape.w;
    radiance *= smoothstep(-.43,-.16,h) * (1.-smoothstep(1.1,1.34,h));
    pixel = vec4(radiance, max(max(radiance.r,radiance.g),radiance.b));
}`;

// The distant atmospheric veil is kept soft while its light redistributes
// across the shape. The detailed curtains are rendered in front of this pass.
const veilVertex = `#version 300 es
precision highp float;
layout(location=0) in vec2 point;
uniform vec2 framing;
uniform float time;
out vec2 nearUV, farUV, screenUV;
out vec2 intensity;
void main() {
    gl_Position = vec4(point * 2. - 1., 0., 1.);
    screenUV = point;
    vec2 p = (vec2(point.x, 1.-point.y) - .5) * framing + .5;
    float t = time * 6.28318530718 / 24.;
    float fold = sin(7.1*p.x + 5.7*p.y - t);
    float shear = sin(12.9*p.y - 7.6*p.x + t*2. + 1.25*fold);
    vec2 base = (p-.5)*.92+.5;
    nearUV = base + vec2(.038*fold+.029*shear, .03*sin(p.x*7. + p.y*3. + t) + .014*shear);
    farUV = base + vec2(.026*sin(p.y*6.+t),.016*cos(p.x*5.-2.*t));
    intensity = vec2(.55 + .13*sin(p.x*15. + p.y*6. + 1.7*fold - t*3.),
                     .44 + .17*sin(p.x*14.4 - p.y*6.9 + t*2.));
}`;
const veilFragment = `#version 300 es
precision highp float;
in vec2 nearUV, farUV, screenUV;
in vec2 intensity;
uniform sampler2D nearLight, farLight, curtainLight;
uniform vec2 diffusion;
out vec4 pixel;
void main() {
    vec3 light = texture(nearLight,nearUV).rgb*intensity.x
               + texture(farLight,farUV).rgb*intensity.y;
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
    const veilPositions = grid(gl, 32, 20);
    const uniforms = {};
    for (const name of ['time','framing','rim[0]','shape','color','projectedSize']) {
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
            gl.uniform1f(uniforms.time,seconds % 24);
            gl.bindVertexArray(positions.vao);
            for (const curtain of curtains) {
                gl.uniform2fv(uniforms['rim[0]'],curtain.rim);
                gl.uniform4fv(uniforms.shape,curtain.shape);
                gl.uniform3fv(uniforms.color,curtain.color);
                gl.drawElements(gl.TRIANGLES,positions.count,gl.UNSIGNED_SHORT,0);
            }
            gl.bindFramebuffer(gl.FRAMEBUFFER,null);
            gl.viewport(0,0,canvas.width,canvas.height);
            gl.clear(gl.COLOR_BUFFER_BIT);
            gl.useProgram(veil);
            gl.uniform1f(veilTime,seconds % 24);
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
