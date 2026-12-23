'use strict';
const el = (tag, text, cls) => {const n=document.createElement(tag);if(text!==undefined)n.textContent=text;if(cls)n.className=cls;return n;};
const github='https://github.com/robrrrrt/applied-coding-bench/blob/main/';
const outcome={pass:'Pass',fail:'Fail',timeout:'Timeout',empty_patch:'Empty patch',unfinished:'No answer',abstained:'Abstained',skipped:'Skipped',agent_error:'Agent error'};
function link(text,path,base=github){const a=el('a',text);a.href=base+path;return a;}
fetch('data.json').then(r=>{if(!r.ok)throw Error(r.status);return r.json();}).then(data=>{
 if(window.renderLeaderboard)window.renderLeaderboard(data);
 const model=document.querySelector('#model'),group=document.querySelector('#group'),search=document.querySelector('#search');
 for(const m of data.models){const o=el('option',m.label);o.value=m.id;model.append(o);}
 for(const [id,title] of data.group_order.map(id=>[id,data.groups[id]])){const o=el('option',title);o.value=id;group.append(o);}
 const render=()=>{
  const query=search.value.trim().toLowerCase(),models=data.models.filter(m=>!model.value||m.id===model.value);
  const rows=data.fixtures.filter(f=>f.status!=='reference'&&(!group.value||f.group===group.value)&&(!query||(`F${f.id} ${f.name} ${f.description}`).toLowerCase().includes(query)));
  const card=document.querySelector('#scorecard'),catalog=document.querySelector('#fixtures');card.replaceChildren();catalog.replaceChildren();
  document.querySelector('#summary').textContent=`${rows.length} fixture${rows.length===1?'':'s'} · ${models.length} model configuration${models.length===1?'':'s'}`;
  for(const [id,title] of data.group_order.map(id=>[id,data.groups[id]])){
   const fixtures=rows.filter(f=>f.group===id);if(!fixtures.length)continue;
   const section=el('details');section.open=!!group.value||!!query;section.append(el('summary',`${title} · ${fixtures.length} fixture${fixtures.length===1?'':'s'}`));
   const wrap=el('div',undefined,'table-scroll'),table=el('table'),head=el('tr');head.append(el('th','Model configuration'));
   for(const f of fixtures){const th=el('th');const a=el('a',`F${f.id} · ${f.name}`);a.href='#F'+f.id;th.append(a);head.append(th);}const thead=el('thead');thead.append(head);table.append(thead);const tbody=el('tbody');
   for(const m of models){const tr=el('tr');tr.append(el('th',m.label));for(const f of fixtures){const td=el('td'),records=data.records.filter(r=>r.series===m.id&&r.fixture_id===f.id&&r.fixture_version===f.version).sort((a,b)=>a.pass-b.pass);if(!records.length)td.append(el('span',f.status==='blocked'?'Unavailable':'Not run','muted'));else{const first=records[0],passed=records.filter(r=>r.outcome==='pass').length,details=el('details'),label=el('summary',records.length===1?(outcome[first.outcome]||first.outcome):`${passed}/${records.length} pass`,passed===records.length?'pass':'other');details.append(label);for(const r of records){details.append(el('h4',`Pass ${r.pass}`));const seconds=r.attempt?.author_seconds??r.grade?.seconds;if(seconds!==undefined)details.append(el('p',`Author/response: ${seconds.toFixed(1)} seconds`));details.append(el('p',outcome[r.outcome]||r.outcome));const usage=r.attempt?.usage;if(usage)details.append(el('p',`Output tokens: ${usage.output_tokens??'—'} · Turns: ${usage.assistant_turns??usage.model_requests??'—'}`));details.append(el('pre',JSON.stringify({checks:r.grades||r.grade,limits:r.limits,parameters:r.policy},null,2)));details.append(link('Run record',r.source,data.source_base||github));}td.append(details);}tr.append(td);}tbody.append(tr);}table.append(tbody);wrap.append(table);section.append(wrap);card.append(section);
   for(const f of fixtures){const article=el('article');article.id='F'+f.id;article.append(el('p',title,'eyebrow'),el('h3',`F${f.id} — ${f.name}`),el('p',f.architecture,'muted'),el('h4','What it does'),el('p',f.description),el('h4','Why it matters'),el('p',f.why));for(const prompt of f.prompts)article.append(link(f.prompts.length>1?`Read prompt: ${prompt.split('/').pop()}`:'Read the prompt',prompt));article.append(el('h4','Independent grading'),el('p',`${f.grading} ${f.coverage}`),el('h4','Observed completion time'),el('p',`Local: ${f.local_time} · Cloud: ${f.cloud_time}`));const params=el('details');params.append(el('summary','Fixture parameters'));const table=el('table');for(const [key,value] of Object.entries(f.parameters)){if(['fixture_id','fixture_version','kind','group'].includes(key))continue;const tr=el('tr');tr.append(el('th',key),el('td',JSON.stringify(value)),el('td',Object.hasOwn(f.overrides,key)?'Fixture override':'Default'));table.append(tr);}const container=el('div',undefined,'table-scroll');container.append(table);params.append(container);article.append(params);catalog.append(article);}
  }
 };
 for(const input of [model,group,search])input.addEventListener('input',render);render();
}).catch(()=>{document.querySelector('#summary').textContent='Results could not be loaded. Refresh the page or open the repository scorecard.';});
