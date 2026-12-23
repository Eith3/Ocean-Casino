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
  p.add_init_script("localStorage.setItem('ocean_t','local300')")
  p.goto(base+'app.html')
  p.wait_for_selector('#scr-lobby.on')
  p.click('#dock [data-s=profile]')
  p.click('[data-p=inventory]')
  p.wait_for_selector('#invGrid .sell')
  assert 'К продаже 1 из 2' in p.inner_text('#invGrid')
  assert p.evaluate("document.getElementById('invGrid').scrollWidth<=document.getElementById('invGrid').clientWidth")
  p.wait_for_timeout(450)
  p.screenshot(path='mix'+str(width)+'.png')
  p.evaluate("S.inventory[0].sellable=0; renderProfile()")
  assert p.locator('#invGrid .sell').count()==0
  assert p.locator('#invGrid button').inner_text()=='Вывести'
  assert not errors,errors
  p.close()
  print('OK mobile',width,flush=True)
 b.close()
