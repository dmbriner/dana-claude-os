// usage: node parse_bundle.js <dir with node_modules/acorn + acorn-walk> <bundle.js>  > cards.json
// Parses (never executes) an IB Vine practice bundle: finds every {question, answer, ...} object literal and turns the compiled JSX into markdown.
const fs=require('fs'), path=require('path');
const acorn=require(path.join(process.argv[2],'node_modules/acorn')); const walk=require(path.join(process.argv[2],'node_modules/acorn-walk'));
const src=fs.readFileSync(process.argv[3],'utf8');
const ast=acorn.parse(src,{ecmaVersion:'latest',sourceType:'script'});
const isJsx=n=>n&&n.type==='CallExpression'&&n.callee.type==='SequenceExpression'&&/^jsxs?$/.test((n.callee.expressions[1].property||{}).name||'');
const BLOCK=new Set(['p','div','h1','h2','h3','h4','h5','blockquote','section']);
function md(n,depth=0){
  if(!n) return '';
  switch(n.type){
    case 'Literal': return n.value==null?'':String(n.value);
    case 'TemplateLiteral': return n.quasis.map(q=>q.value.cooked).join('');
    case 'ArrayExpression': return n.elements.map(e=>md(e,depth)).join('');
    case 'ConditionalExpression': return md(n.consequent,depth);
    case 'LogicalExpression': return md(n.right,depth);
    case 'BinaryExpression': return md(n.left,depth)+md(n.right,depth);
    case 'ObjectExpression': return '';
  }
  if(isJsx(n)){
    const [tagN,propsN]=n.arguments; const tag=tagN.type==='Literal'?tagN.value:'frag';
    const props={}; if(propsN&&propsN.type==='ObjectExpression') for(const p of propsN.properties) if(p.key) props[p.key.name||p.key.value]=p.value;
    const kids=props.children;
    const inner=(d=depth)=>kids?md(kids,d):'';
    if(tag==='br') return '\n';
    if(tag==='strong'||tag==='b') return '**'+inner()+'**';
    if(tag==='em'||tag==='i') return '*'+inner()+'*';
    if(tag==='sup') return '^'+inner(); if(tag==='sub') return '_'+inner();
    if(tag==='li') return '\n'+'  '.repeat(Math.max(0,depth-1))+'- '+inner(depth+1);
    if(tag==='ul'||tag==='ol'){ let s=md(kids,depth+1); if(tag==='ol'){let k=0;s=s.replace(/\n(\s*)- /g,(m,sp)=>sp.length===2*depth?`\n${sp}${++k}. `:m);} return '\n'+s+'\n'; }
    if(tag==='table'||tag==='tbody'||tag==='thead') return '\n'+inner()+'\n';
    if(tag==='tr') return '\n|'+inner(); if(tag==='td'||tag==='th') return inner().trim()+'|';
    if(BLOCK.has(tag)) return '\n'+inner()+'\n';
    return inner();
  }
  if(n.type==='CallExpression') return n.arguments.map(a=>md(a,depth)).join('');
  return '';
}
const clean=s=>s.replace(/ /g,' ').replace(/[ \t]+\n/g,'\n').replace(/\n{3,}/g,'\n\n').trim();
function plain(v){ if(!v) return null; if(v.type==='Literal') return v.value; if(v.type==='ArrayExpression') return v.elements.map(plain); if(v.type==='UnaryExpression'&&v.operator==='!') return !v.argument.value; if(v.type==='ObjectExpression'){const o={};for(const p of v.properties) if(p.key) o[p.key.name||p.key.value]=plain(p.value);return o;} if(isJsx(v)||v.type==='TemplateLiteral') return clean(md(v)); return null; }
const out=[];
walk.simple(ast,{ObjectExpression(o){
  const keys=o.properties.map(p=>p.key&&(p.key.name||p.key.value));
  if(!keys.includes('question')||!keys.includes('answer')) return;
  const rec={};
  for(const p of o.properties){ if(!p.key) continue; const k=p.key.name||p.key.value;
    rec[k]=(k==='question'||k==='answer')?clean(md(p.value)):plain(p.value); }
  out.push(rec);
}});
process.stdout.write(JSON.stringify(out));
