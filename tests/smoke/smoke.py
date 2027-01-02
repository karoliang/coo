#!/usr/bin/env python3
"""Offline smoke checks against temporary git and fake gh state."""
import json, os, pathlib, subprocess, sys, tempfile, time
ROOT=pathlib.Path(__file__).resolve().parents[2]; TOOLS=ROOT/'tools'
class Smoke:
 def __init__(self):
  self.tmp=tempfile.TemporaryDirectory(prefix='coo-smoke-');self.root=pathlib.Path(self.tmp.name);self.repos=self.root/'repos';self.repos.mkdir();self.state_dir=self.root/'state';self.remote=self.root/'remote.git';self.git('init','--bare',self.remote);self.repo=self.repos/'product';self.git('clone',self.remote,self.repo);self.git('-C',self.repo,'checkout','-b','main');self.git('-C',self.repo,'config','user.name','Smoke User');self.git('-C',self.repo,'config','user.email','smoke@example.invalid');(self.repo/'README.md').write_text('smoke base\n');self.git('-C',self.repo,'add','README.md');self.git('-C',self.repo,'commit','-m','base');self.git('-C',self.repo,'push','-u','origin','main')
  self.bin=self.root/'bin';self.bin.mkdir();gh=self.bin/'gh';gh.write_text(f'#!/bin/sh\nexec {sys.executable} {ROOT / "tests/smoke/fake_gh.py"} "$@"\n');gh.chmod(0o755);self.state_file=self.root/'gh.json';self.write_state();self.config=self.root/'coo.toml';agent=ROOT/'tests/smoke/agent.py'
  self.config.write_text(f'''[site]\norg="example-org"\nrepos_root="{self.repos}"\nstate_dir="{self.state_dir}"\nmailbox_root="{self.root/'mailbox'}"\nverdicts_file="{self.root/'verdicts.jsonl'}"\ndecisions_log="{self.root/'decisions.md'}"\nkill_switch="{self.root/'disabled'}"\n[repos]\nnames=["product"]\n[repos.caps.default]\nauthor_live=4\nauthor_per_run=4\nsensitive_live=2\nspec_per_run=4\nspec_live=4\nrework_per_run=2\n[lanes]\nspawn_cmd="tools/coo-lane-reference.sh spawn"\nlist_cmd="tools/coo-lane-reference.sh list"\nauthor_lane="author"\nauthor_lane_big="author-big"\nreviewer_lane="reviewer"\nspec_lane="spec"\nseat_review_lanes=["reviewer"]\nsecurity_lanes=["security"]\n[lanes.commands]\nauthor="{sys.executable} {agent}"\nauthor-big="{sys.executable} {agent}"\nspec="{sys.executable} {agent}"\nreviewer="{sys.executable} {agent}"\nsecurity="{sys.executable} {agent}"\n[merge]\nmethod="squash"\nbase_branch="main"\nseat_merge=true\n[security]\ntrusted_associations=["OWNER","MEMBER","COLLABORATOR"]\ntrusted_label="coo-approved"\n[checks]\nrequired_fallback=["build","test"]\nfail_age_minutes=0\n[gates]\nloosening_regex="(baseline|allowlist|codeowners|\\\\.github/)"\n[tidy]\nworktree_min_idle_hours=0\nmax_worktrees_per_run=20\nworktree_dir=".worktrees"\n''')
 def call(self,*a,env=None,check=True):
  e=os.environ.copy();e['COO_CONFIG']=str(self.config) if hasattr(self,'config') else '';e['FAKE_GH_STATE']=str(self.state_file) if hasattr(self,'state_file') else '';e['PATH']=str(self.bin)+os.pathsep+e.get('PATH','') if hasattr(self,'bin') else e.get('PATH','');e.update(env or {});p=subprocess.run(list(map(str,a)),cwd=ROOT,env=e,capture_output=True,text=True)
  if check and p.returncode:raise AssertionError(f'{a}: {p.returncode}\n{p.stdout}\n{p.stderr}')
  return p
 def git(self,*a):return self.call('git',*a)
 def write_state(self,issues=None,prs=None):self.state_file.write_text(json.dumps({'issues':issues or [],'issues_by_number':{},'prs':prs or {},'mutations':[],'protection':{'required_status_checks':{'contexts':['build','test']}}},indent=2)+'\n')
 def state(self):return json.loads(self.state_file.read_text())
 def save(self,x):self.state_file.write_text(json.dumps(x,indent=2)+'\n')
 def issue(self,n=1,body=None,labels=('ready-for-author',)):return {'number':n,'title':f'Smoke ticket {n}','body':body or '```\ntask_class: CAN\ntier: B\nallowed_files: README.md\ncheck: python3 -m unittest\nexpect: pass\nsplit: none\n```','author_association':'OWNER','labels':[{'name':x} for x in labels]}
 def wait(self,tag):
  end=time.monotonic()+8
  while time.monotonic()<end:
   if tag not in self.call('tools/coo-lane-reference.sh','list').stdout:return
   time.sleep(.05)
  raise AssertionError('worker timeout '+tag)
 def author(self, skip=True):
  self.write_state([self.issue()]);self.call(sys.executable,TOOLS/'coo-autofill.py','--repo','product');self.wait('issue1');s=self.state();assert 'lane-claimed' in [x['name'] for x in s['issues_by_number']['1']['labels']];p=next(iter(s['prs'].values()));assert p['headRefOid'] and p['body']=='Closes #1';assert self.call(sys.executable,TOOLS/'coo-allowed-files.py','product',str(p['number'])).returncode==0;p['files'].append({'path':'escape.txt'});p['changedFiles']+=1;self.save(s);assert self.call(sys.executable,TOOLS/'coo-allowed-files.py','product',str(p['number']),check=False).returncode==5
  if skip:
   self.write_state([self.issue(2)|{'author_association':'NONE'},self.issue(3,'no spec',())]);self.call(sys.executable,TOOLS/'coo-autofill.py','--repo','product');assert not self.state()['prs']
 def gates(self):
  self.author(skip=False);s=self.state();p=next(iter(s['prs'].values()));p['files']=[{'path':'README.md'}];p['changedFiles']=1;p['statusCheckRollup']=[{'name':'build','conclusion':'SUCCESS'},{'name':'test','conclusion':'SUCCESS'}];self.save(s);n=str(p['number']);h=p['headRefOid'];ref=p['headRefName'];self.call(sys.executable,TOOLS/'coo-verdict.py','author','--repo','product','--ref',ref,'--session','writer');out=self.root/'verdict';out.write_text('verdict: PASS '+'0'*40+'\n');wrong=self.call('bash',TOOLS/'coo-ship.sh','product',n,'0'*40,'wrong head',env={'COO_SEAT':'1'},check=False);assert wrong.returncode!=0
  p['statusCheckRollup']=[{'name':'build','conclusion':'FAILURE'}];self.save(s);assert self.call(sys.executable,TOOLS/'coo-ci.py','product',n,check=False).returncode!=0;assert self.call('bash',TOOLS/'coo-ship.sh','product',n,h,'red CI',env={'COO_SEAT':'1'},check=False).returncode!=0
  p['statusCheckRollup']=[];self.save(s);assert self.call(sys.executable,TOOLS/'coo-ci.py','product',n,check=False).returncode!=0
  p['statusCheckRollup']=[{'name':'build','conclusion':'SUCCESS'},{'name':'test','conclusion':'SUCCESS'}];p['body']='Closes #999';self.save(s);assert self.call('bash',TOOLS/'coo-ship.sh','product',n,h,'missing spec',env={'COO_SEAT':'1'},check=False).returncode!=0;p['body']='Closes #1';self.save(s)
  assert self.call('bash',TOOLS/'coo-ship.sh','product',n,h,'missing verdict',env={'COO_SEAT':'1'},check=False).returncode!=0
  out.write_text(f'verdict: PASS {h}\n');args=[sys.executable,TOOLS/'coo-verdict.py','record','--repo','product','--pr',n,'--head',h,'--lane','reviewer','--reviewer','writer','--author','writer','--out',out];self_review=self.call(*args,check=False);assert self_review.returncode!=0, self_review.stdout+self_review.stderr
  wrong_verdict=self.call(sys.executable,TOOLS/'coo-verdict.py','record','--repo','product','--pr',n,'--head','0'*40,'--lane','reviewer','--reviewer','reviewer','--author','writer','--out',out,check=False);assert wrong_verdict.returncode!=0, wrong_verdict.stdout+wrong_verdict.stderr
  args[args.index('--reviewer')+1]='reviewer';self.call(*args);assert self.call(sys.executable,TOOLS/'coo-ci.py','product',n).returncode==0;self.call('bash',TOOLS/'coo-ship.sh','product',n,h,'smoke',env={'COO_SEAT':'1'});assert next(iter(self.state()['prs'].values()))['merged'] and (self.root/'decisions.md').exists()
  s=self.state();s['issues'].append(self.issue(2,'```\ntask_class: CAN\ntier: C\nallowed_files: .github/workflows/check.yml\ncheck: python3 -m unittest\nexpect: pass\nsplit: none\n```',()));s['prs']['2']={'number':2,'headRefName':'example-org/issue2','headRefOid':h,'title':'Tier C smoke','body':'Closes #2','files':[{'path':'.github/workflows/check.yml'}],'changedFiles':1,'statusCheckRollup':[{'name':'build','conclusion':'SUCCESS'},{'name':'test','conclusion':'SUCCESS'}],'headRepo':'example-org/product','baseRefName':'main'};self.save(s);tier=self.call('bash',TOOLS/'coo-ship.sh','product','2',h,'seat',env={'COO_SEAT':'1'},check=False);assert tier.returncode!=0 and 'file for-stamp' in tier.stdout
 def pipeline(self):
  self.write_state([self.issue(4,'No spec',())]);self.call(sys.executable,TOOLS/'coo-pipeline.py','--repo','product');self.wait('issue4-spec');self.call(sys.executable,TOOLS/'coo-pipeline.py','--repo','product');s=self.state();assert 'ready-for-author' in [x['name'] for x in s['issues_by_number'].get('4',{}).get('labels',[])] and s.get('comments'), s
  self.write_state([self.issue(5,'Tier C ticket',())|{'title':'tier-c-smoke ticket'}]);self.call(sys.executable,TOOLS/'coo-pipeline.py','--repo','product');self.wait('issue5-spec');self.call(sys.executable,TOOLS/'coo-pipeline.py','--repo','product');s=self.state();assert 'spec-proposed' in [x['name'] for x in s['issues_by_number']['5']['labels']] and list((self.root/'mailbox').glob('product/inbox/spec-proposed-5.md'))
  query='number,headRefName,headRefOid,statusCheckRollup,isDraft,labels,files,title,body,isCrossRepository'
  work=self.state_dir/'product'/'work';work.mkdir(parents=True,exist_ok=True);(work/'issue17-autofill-prompt.md').write_text('live PR rework prompt\n')
  def live_pr(association='OWNER',fork=False):
   return {'number':17,'headRefName':'example-org/issue17','headRefOid':'a'*40,'title':'live pipeline smoke','body':'Closes #17','labels':[],'files':[{'filename':'README.md'}],'statusCheckRollup':[{'name':'build','conclusion':'FAILURE','completedAt':'2000-01-01T00:00:00Z'}],'isCrossRepository':fork,'author_association':association,'headRepo':'example-org/product','baseRefName':'main'}
  def run_live(pr,launch):
   state_path=self.state_dir/'pipeline-state-product.json'
   state_path.unlink(missing_ok=True);self.write_state([],{'17':pr});result=self.call(sys.executable,TOOLS/'coo-pipeline.py','--repo','product')
   s=self.state();calls=[c for c in s['calls'] if c[:2]==['pr','list']]
   assert calls and calls[-1][calls[-1].index('--json')+1]==query, calls
   assert any(c[:2]==['api','repos/example-org/product/pulls/17'] for c in s['calls']), s['calls']
   rw=json.loads(state_path.read_text()).get('rework',{})
   assert (rw.get('17',{}).get('attempts')==1)==launch,(pr,rw,s['calls'],result.stdout,result.stderr)
   if launch:self.wait('issue17')
  run_live(live_pr(),True)
  run_live(live_pr('NONE'),False)
  run_live(live_pr('OWNER',True),False)
  self.author(skip=False);s=self.state();p=next(iter(s['prs'].values()));p['statusCheckRollup']=[{'name':'build','conclusion':'FAILURE','completedAt':'2000-01-01T00:00:00Z'}];self.save(s);(self.state_dir/'product'/'work'/'issue1-autofill-prompt.md').write_text('retry smoke prompt\n');fx=self.root/'rework.json';fx.write_text(json.dumps({'issues':[],'prs':[p],'workers':[],'required':['build']}));self.call(sys.executable,TOOLS/'coo-pipeline.py','--repo','product','--fixture',fx);self.wait('issue1');rw=json.loads((self.state_dir/'pipeline-state-product.json').read_text());assert rw['rework'][str(p['number'])]['attempts']==1
 def state_snapshot(self):
  ignored={'logs'}
  files=[]
  if self.state_dir.exists():
   for p in sorted(self.state_dir.rglob('*')):
    rel=p.relative_to(self.state_dir)
    if rel.parts[0] in ignored:continue
    if p.is_file():files.append((str(rel),p.read_bytes()))
    elif p.is_dir():files.append((str(rel),None))
  wt=self.call('git','-C',self.repo,'worktree','list','--porcelain').stdout
  refs=self.call('git','-C',self.repo,'for-each-ref','--format=%(refname) %(objectname)','refs/heads').stdout
  workers=self.call('tools/coo-lane-reference.sh','list').stdout
  paths=sorted(str(p.relative_to(self.repo)) for p in (self.repo/'.worktrees').rglob('*')) if (self.repo/'.worktrees').exists() else []
  return workers,wt,refs,paths,files
 def failures(self):
  self.write_state([self.issue()]);cmds=[[sys.executable,TOOLS/'coo-autofill.py','--repo','product'],[sys.executable,TOOLS/'coo-pipeline.py','--repo','product'],[sys.executable,TOOLS/'coo-ci.py','product','1'],[sys.executable,TOOLS/'coo-allowed-files.py','product','1'],['bash',TOOLS/'coo-ship.sh','product','1','0'*40,'x'],[sys.executable,TOOLS/'coo-reap.py','--repo','product']]
  for mode in ('404','502','empty','rotate'):
   for c in cmds:
    before=self.state_snapshot();gh_before=self.state();r=self.call(*c,env={'COO_FAKE_GH_FAILURE':mode},check=False);gh_after=self.state();after=self.state_snapshot()
    assert 'Traceback' not in r.stderr, (mode,c,r.stdout,r.stderr)
    assert before==after, (mode,c,'worker/worktree/coo state changed',before,after,r.stdout,r.stderr)
    assert gh_before.get('mutations',[])==gh_after.get('mutations',[]) and not gh_after.get('prs'), (mode,c,gh_after,r.stdout,r.stderr)
  self.write_state([self.issue()]);healthy=self.call(sys.executable,TOOLS/'coo-autofill.py','--repo','product');assert healthy.returncode==0,healthy.stdout+healthy.stderr
  self.wait('issue1');recovered=self.state();assert recovered['prs'] and 'lane-claimed' in [x['name'] for x in recovered['issues_by_number']['1']['labels']],recovered
 def cleaners(self):
  self.call(sys.executable,TOOLS/'coo-reap.py','--repo','product');self.call('bash',TOOLS/'coo-tidy.sh');self.call(sys.executable,TOOLS/'coo-clean.py','all');(self.root/'disabled').touch();assert self.call(sys.executable,TOOLS/'coo-pipeline.py','--repo','product',check=False).returncode!=0;assert self.call(sys.executable,TOOLS/'coo-reap.py','--repo','product','--apply',check=False).returncode!=0;stale=self.state_dir/'stale.tmp';stale.write_text('retain under kill switch');assert self.call(sys.executable,TOOLS/'coo-clean.py','--apply','all',check=False).returncode!=0;assert stale.exists();assert self.call('bash',TOOLS/'coo-tidy.sh','--apply',check=False).returncode==7
 def ledger(self):
  (self.root/'disabled').unlink(missing_ok=True);self.call(sys.executable,TOOLS/'coo_launches.py','launch','--repo','product','--lane','author','--tag','issue77');p=self.state_dir/'launches.jsonl';lid=json.loads(p.read_text().splitlines()[-1])['id'];self.call(sys.executable,TOOLS/'coo_launches.py','outcome','--id',lid,'--outcome','pr_opened','--pr','77');assert 'pr_opened' in self.call(sys.executable,TOOLS/'coo_launches.py','report','--window','1h').stdout
 def reset_repo(self):
  wt=self.call('git','-C',self.repo,'worktree','list','--porcelain',check=False).stdout
  for line in wt.splitlines():
   if line.startswith('worktree ') and '/.worktrees/' in line:self.call('git','-C',self.repo,'worktree','remove','--force',line[len('worktree '):],check=False)
  self.call('git','-C',self.repo,'worktree','prune',check=False)
  for b in self.call('git','-C',self.repo,'for-each-ref','--format=%(refname:short)','refs/heads/').stdout.split():
   if b.startswith('example-org/'):self.call('git','-C',self.repo,'branch','-D',b,check=False)
  for b in self.call('git','-C',self.repo,'for-each-ref','--format=%(refname:short)','refs/remotes/origin/').stdout.split():
   if b.startswith('origin/example-org/'):self.call('git','-C',self.repo,'push','origin','--delete',b.split('/',1)[1],check=False)
 def close(self):self.tmp.cleanup()
def main():
 s=Smoke();ok=True;(s.root/'disabled').unlink(missing_ok=True)
 for label,fn in [('trusted author, local PR, allowed files and skips',s.author),('verdict, CI and exact-head ship gate',s.gates),('pipeline spec lane',s.pipeline),('failure injection safe stops',s.failures),('cleaner and kill switch',s.cleaners),('launch ledger',s.ledger)]:
  s.reset_repo()
  try:fn();print('PASS '+label)
  except Exception as e:print(f'FAIL {label}: {type(e).__name__}: {e!r}');ok=False
 s.close();return 0 if ok else 1
if __name__=='__main__':raise SystemExit(main())
