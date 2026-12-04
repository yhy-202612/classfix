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
const vertexSource = `#version 300 es
precision highp float;
layout(location=0) in vec2 point;
uniform vec2 framing;
uniform float time;
out vec2 nearUV, farUV;
out vec4 excitation;
out vec2 phaseCoord;
void main() {
    gl_Position = vec4(point * 2.0 - 1.0, 0.0, 1.0);
    vec2 p = (vec2(point.x, 1.0-point.y) - 0.5) * framing + 0.5;
    float t = time;
    // The broad drape leans into a rolling fold. Smooth displacement at
    // three spatial scales keeps neighbouring filaments together.
    float crest = sin(5.5*p.x + 3.1*p.y - t*0.18);
    float fold = sin(12.6*p.y - 5.1*p.x + 1.8*crest + t*0.31);
    float shear = sin(17.5*p.x + 6.0*p.y - 1.3*fold - t*0.43);
    vec2 flow = vec2(0.022*crest + 0.011*fold + 0.004*shear,
                     0.012*sin(4.1*p.x - 5.2*p.y + t*0.16) - 0.008*fold);
    // Leave a little overscan so a deformed edge never pulls empty texels into view.
    vec2 base = (p - 0.5)*0.945 + 0.5;
    nearUV = base + flow;
    farUV = base + vec2(0.012*sin(5.5*p.y + t*0.13) + 0.005*sin(9.0*p.x - t*0.21),
                        0.008*cos(6.1*p.x + 2.8*p.y - t*0.12));

    float s = nearUV.x + nearUV.y*(0.08 + 0.11*sin(6.5*nearUV.y))
              + 0.026*sin(11.0*nearUV.y + 4.2*nearUV.x);
    float packet = sin(15.0*s + 1.85*sin(6.2*p.y - t*0.13) - t*0.53);
    excitation.x = 0.95 + 0.19*packet + 0.10*fold;
    excitation.y = 0.93 + 0.14*sin(11.0*p.x + 4.5*p.y + t*0.28);
    excitation.z = smoothstep(0.15, 0.96, packet);
    excitation.w = 0.5 + 0.5*sin(t*0.17 + s*8.0);
    phaseCoord = vec2(s, nearUV.y);
}`;

const fragmentSource = `#version 300 es
precision highp float;
in vec2 nearUV, farUV;
in vec4 excitation;
in vec2 phaseCoord;
uniform sampler2D nearLight, farLight;
uniform float time;
out vec4 pixel;
void main() {
    vec3 nearColor = texture(nearLight, nearUV).rgb;
    vec3 farColor = texture(farLight, farUV).rgb;
    // Moving field-aligned rays live inside the body of the near curtain;
    // the opacity envelope follows the shape of the light at this instant.
    float linePhase = phaseCoord.x*1290.0 + 5.0*sin(phaseCoord.x*92.0 - time*0.35)
                      + phaseCoord.y*2.0 - time*1.25;
    float aa = 1.0-smoothstep(1.4, 3.1, fwidth(linePhase));
    float rays = aa*(0.5 + 0.5*cos(linePhase));
    rays *= rays*rays;
    float body = max(nearColor.g, nearColor.b);
    float shimmer = (rays-0.28) * smoothstep(0.05,0.65,body) * excitation.z;
    vec3 light = nearColor*(excitation.x + 0.13*shimmer) + farColor*excitation.y;
    light.b += nearColor.g * (0.03 + 0.07*excitation.w);
    light = clamp(light, 0.0, 1.0);
    // Premultiplied alpha gives bright folds atmospheric opacity. The
    // fixed star field underneath remains sharp even at a lower effects resolution.
    float opacity = max(max(light.r, light.g), light.b);
    pixel = vec4(light, opacity);
}`;

function compile(gl, type, source) {
    const shader = gl.createShader(type);
    gl.shaderSource(shader, source);
    gl.compileShader(shader);
    if (!gl.getShaderParameter(shader, gl.COMPILE_STATUS)) throw Error(gl.getShaderInfoLog(shader));
    return shader;
}

function grid(gl) {
    const cols = 86, rows = 52;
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
    gl.bindVertexArray(gl.createVertexArray());
    gl.bindBuffer(gl.ARRAY_BUFFER, gl.createBuffer());
    gl.bufferData(gl.ARRAY_BUFFER, new Float32Array(vertices), gl.STATIC_DRAW);
    gl.enableVertexAttribArray(0);
    gl.vertexAttribPointer(0, 2, gl.FLOAT, false, 0, 0);
    gl.bindBuffer(gl.ELEMENT_ARRAY_BUFFER, gl.createBuffer());
    gl.bufferData(gl.ELEMENT_ARRAY_BUFFER, new Uint16Array(triangles), gl.STATIC_DRAW);
    return triangles.length;
}

function createScene(gl, images) {
    const program = gl.createProgram();
    for (const [type, source] of [[gl.VERTEX_SHADER,vertexSource],[gl.FRAGMENT_SHADER,fragmentSource]]) {
        const shader = compile(gl,type,source);
        gl.attachShader(program,shader);
        gl.deleteShader(shader);
    }
    gl.linkProgram(program);
    if (!gl.getProgramParameter(program,gl.LINK_STATUS)) throw Error(gl.getProgramInfoLog(program));
    gl.useProgram(program);
    const positions = grid(gl);
    images.forEach((image,index) => {
        gl.activeTexture(gl.TEXTURE0 + index);
        gl.bindTexture(gl.TEXTURE_2D,gl.createTexture());
        gl.texImage2D(gl.TEXTURE_2D,0,gl.RGB,gl.RGB,gl.UNSIGNED_BYTE,image);
        gl.texParameteri(gl.TEXTURE_2D,gl.TEXTURE_MIN_FILTER,gl.LINEAR_MIPMAP_LINEAR);
        gl.texParameteri(gl.TEXTURE_2D,gl.TEXTURE_MAG_FILTER,gl.LINEAR);
        gl.texParameteri(gl.TEXTURE_2D,gl.TEXTURE_WRAP_S,gl.CLAMP_TO_EDGE);
        gl.texParameteri(gl.TEXTURE_2D,gl.TEXTURE_WRAP_T,gl.CLAMP_TO_EDGE);
        gl.generateMipmap(gl.TEXTURE_2D);
        gl.uniform1i(gl.getUniformLocation(program,index ? 'farLight' : 'nearLight'),index);
    });
    const framing = gl.getUniformLocation(program,'framing');
    const time = gl.getUniformLocation(program,'time');
    return {
        size(width,height,aspect) {
            canvas.width = width;
            canvas.height = height;
            gl.viewport(0,0,width,height);
            // Portrait keeps the principal fold; wide panels expand around the same centre.
            const fx = Math.min(1, Math.pow(aspect/(16/9),0.65));
            const fy = Math.min(1, (16/9)/aspect);
            starField.style.transform = 'scale(' + 1/fx + ',' + 1/fy + ')';
            gl.uniform2f(framing,fx,fy);
        },
        draw(seconds) {
            gl.uniform1f(time,seconds);
            gl.drawElements(gl.TRIANGLES,positions,gl.UNSIGNED_SHORT,0);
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
        const native = Math.min(dpr,maxDimension/longSide);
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
