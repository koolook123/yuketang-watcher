/**
 * 雨课堂浏览器一键绑定 - 抓包引擎
 * 启动有头 Chrome，监听 XHR/fetch，自动识别列表接口与登录态，写入会话目录。
 * 通信协议：sessionDir/control.json 中的 stop=true 会关闭浏览器并退出。
 */
const fs = require('fs');
const path = require('path');
const { chromium } = require('playwright');

const sessionDir = process.argv[2];
const startUrl = process.argv[3] || 'https://www.yuketang.cn/';
const timeoutMs = parseInt(process.argv[4] || '600000', 10);
const controlPath = path.join(sessionDir, 'control.json');
const capturedPath = path.join(sessionDir, 'captured.json');
const statePath = path.join(sessionDir, 'state.json');

const COMMON_FIELDS = ['id','title','name','course','coursename','content','text',
  'createtime','published_at','publishedat','teacher','publisher','url','detailurl',
  'homeworkid','exerciseid','discussionid','taskid','subject','desc','preview'];
const AUTH_KEYS = ['authorization','token','x-token','accesstoken','access-token','cookie','sessionid','x-session'];

let captured = [];
let seen = new Set();
let stopped = false;

function writeJson(p, obj){ try{ fs.writeFileSync(p, JSON.stringify(obj, null, 2), 'utf8'); }catch(e){} }
function setState(obj){ writeJson(statePath, Object.assign({updated: Date.now()}, obj)); }
function flush(){ writeJson(capturedPath, captured); }

function flattenKeys(obj, prefix, depth){
  const out = [];
  if(depth > 3 || obj === null || typeof obj !== 'object') return out;
  for(const k of Object.keys(obj)){
    const p = prefix ? prefix + '.' + k : k;
    out.push(p);
    const v = obj[k];
    if(Array.isArray(v)){
      if(v.length && typeof v[0] === 'object') out.push(p + '[].' + Object.keys(v[0]).slice(0,12).join(','));
    } else if(typeof v === 'object') {
      out.push(...flattenKeys(v, p, depth+1));
    }
  }
  return out;
}

function findListArrays(obj, prefix, depth, results){
  if(depth > 4 || obj === null || typeof obj !== 'object') return;
  for(const k of Object.keys(obj)){
    const v = obj[k];
    const p = prefix ? prefix + '.' + k : k;
    if(Array.isArray(v) && v.length >= 1 && typeof v[0] === 'object'){
      const keys = Object.keys(v[0]).map(x=>x.toLowerCase());
      const hit = keys.filter(k2 => COMMON_FIELDS.includes(k2)).length;
      results.push({ path: p, count: v.length, sampleKeys: Object.keys(v[0]).slice(0,20), score: hit });
    } else if(typeof v === 'object'){
      findListArrays(v, p, depth+1, results);
    }
  }
}

function isCandidate(url, resourceType){
  if(resourceType && !['xhr','fetch'].includes(resourceType)) return false;
  if(/\.(js|css|png|jpg|jpeg|gif|svg|ico|woff2?|ttf|map)(\?|$)/i.test(url)) return false;
  return true;
}

(async () => {
  const exe = process.env.CHROME_PATH || 'C:\\Program Files\\Google\\Chrome\\Application\\chrome.exe';
  let browser;
  try {
    browser = await chromium.launch({ headless: false, executablePath: fs.existsSync(exe) ? exe : undefined });
    const context = await browser.newContext({ viewport: { width: 1280, height: 900 } });
    const page = await context.newPage();
    setState({ phase: 'browser_open', message: '浏览器已打开，请在里面登录雨课堂并点进课程作业/习题/讨论' });
    console.log('BROWSER_OPEN', startUrl);

    page.on('response', async (resp) => {
      try {
        const req = resp.request();
        const url = req.url();
        if(!isCandidate(url, req.resourceType())) return;
        const ct = (resp.headers()['content-type'] || '');
        if(ct.indexOf('json') < 0 && ct.indexOf('javascript') < 0) return;
        let body = null;
        try { body = await resp.json(); } catch(e){ return; }
        if(body === null || typeof body !== 'object') return;
        const key = req.method() + ' ' + url.split('?')[0];
        if(seen.has(key)) return;
        seen.add(key);

        const headers = req.headers();
        const auth = {};
        for(const hk of Object.keys(headers)){
          if(AUTH_KEYS.includes(hk.toLowerCase())) auth[hk] = headers[hk];
        }
        let postData = null;
        try { const pd = req.postData(); if(pd) postData = JSON.parse(pd); } catch(e){ postData = req.postData(); }
        const lists = [];
        findListArrays(body, '', 0, lists);
        lists.sort((a,b)=>b.score-a.score);

        captured.push({
          method: req.method(),
          url: url,
          path: url.replace(/^https?:\/\/[^/]+/, ''),
          host: (url.match(/^https?:\/\/[^/]+/) || [''])[0],
          headers: headers,
          auth: auth,
          postData: postData,
          status: resp.status(),
          topKeys: Object.keys(body).slice(0,12),
          lists: lists.slice(0,4),
          keys: flattenKeys(body, '', 0).slice(0,40),
          sample: JSON.stringify(body).slice(0, 600),
          ts: Date.now()
        });
        flush();
        console.log('CAPTURED', captured.length, url.slice(0,120));
      } catch(e){}
    });

    await page.goto(startUrl, { waitUntil: 'domcontentloaded', timeout: 30000 }).catch(e=>{
      setState({ phase: 'nav_warn', message: '打开网址遇到问题，你也可以在浏览器里手动输入雨课堂网址：' + startUrl });
    });

    const deadline = Date.now() + timeoutMs;
    while(!stopped && Date.now() < deadline){
      await page.waitForTimeout(600);
      try {
        if(fs.existsSync(controlPath)){
          const ctl = JSON.parse(fs.readFileSync(controlPath,'utf8'));
          if(ctl.stop) stopped = true;
        }
      } catch(e){}
    }

    setState({ phase: stopped ? 'stopped' : 'timeout', message: stopped ? '绑定已完成，浏览器即将关闭' : '超时自动关闭', captured: captured.length });
    await browser.close();
    console.log('DONE', captured.length);
    process.exit(0);
  } catch(e){
    setState({ phase:'error', message: String(e && e.message || e) });
    console.error('FATAL', e && e.message || e);
    if(browser) try{ await browser.close(); }catch(_){}
    process.exit(1);
  }
})();
