// Builds out/index.html: one self-contained file with three.js, the dashboard, Xbot.glb and the grass texture inlined.
import {build} from 'esbuild';
import {readFileSync,writeFileSync,mkdirSync,existsSync} from 'node:fs';

const result=await build({
  entryPoints:['src/helio.js'],bundle:true,format:'iife',minify:true,write:false,target:'es2020',
  loader:{'.json':'json','.css':'text'},legalComments:'eof'
});
const app=result.outputFiles[0].text.replace(/<\/script/gi,'<\\/script');
const xbot=readFileSync('assets/Xbot.glb').toString('base64');
const grass=readFileSync('assets/grass.jpg').toString('base64');
const assets='window.__XBOT_B64="'+xbot+'";window.__GRASS_URI="data:image/jpeg;base64,'+grass+'";';
// the team's Command Centre dashboard on recorded backend data (vsf-command-centre/scripts/make_offline_dash.mjs)
const team=existsSync('src/teamdash.html')?'<script type="text/plain" id="teamdash">'+readFileSync('src/teamdash.html').toString('base64')+'</script>\n':'';
const html0=readFileSync('template.html','utf8').replace('/*APP*/',()=>assets+app);
const at=html0.lastIndexOf('</body>'),html=html0.slice(0,at)+team+html0.slice(at);
mkdirSync('out',{recursive:true});
writeFileSync('out/index.html',html);
console.log('out/index.html',(html.length/1048576).toFixed(1)+' MB');
