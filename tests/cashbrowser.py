from playwright.sync_api import sync_playwright
import sys
base=sys.argv[1]
with sync_playwright() as pw:
 b=pw.chromium.launch(args=['--no-sandbox'])
 for width in [320,390]:
  p=b.new_page(viewport={'width':width,'height':820},locale='ru-RU')
  errors=[]
  p.set_default_timeout(3900)
  p.on('pageerror',lambda e: errors.append(str(e)))
  p.route('**/*',lambda r:r.continue_() if r.request.url.startswith(base) else r.abort())
  p.add_init_script("localStorage.setItem('ocean_t','local100')")
  p.goto(base+'app.html')
  p.wait_for_selector('#scr-lobby.on')
  p.click('#dock [data-s=profile]')
  p.click('#admEntry')
  p.click('#admTabs [data-a=set]')
  p.wait_for_selector('#cashControls button')
  btn=p.locator('#cashControls button')
  assert btn.count()==2
  assert p.evaluate("document.getElementById('cashControls').getBoundingClientRect().right<=innerWidth")
  btn.first.click();p.click('#cashNo')
  assert 'Отключить' in btn.first.inner_text()
  for i in [0,1,0,1]:
   text=btn.nth(i).inner_text()
   btn.nth(i).click();p.click('#cashYes')
   p.wait_for_function("([i,t])=>document.querySelectorAll('#cashControls button')[i].innerText!==t",arg=[i,text])
  assert not errors,errors
  print('OK payment buttons',width)
  p.close()
