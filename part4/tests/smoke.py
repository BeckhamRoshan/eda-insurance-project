import re, sys
sys.path.insert(0, '.')
from eda_app.web import app
c = app.test_client()
def show(r, n=1500):
    t = re.sub(r'<[^>]+>', ' ', r.data.decode()); t = re.sub(r'\s+', ' ', t); print(r.status_code, t[:n]); print()
r = c.post('/quote/new', data=dict(name='Keith Garage Owner', dob='1971-04-02', tax_id='999-11-2222', line1='12 Main St',
                                   city='Eutaw', zip5='10093', channel='AGENT', sitcode='17', plan='AH02', coverage='50000',
                                   riders=['AH02R1']))
loc = r.headers['Location']; qid = loc.rsplit('/', 1)[1]
show(c.get(loc))
c.post(f'/quote/{qid}/respond', data={'answer': 'accept'})
show(c.post(f'/quote/{qid}/apply', data={'conditions': ['DIAB'], 'tobacco': 'no'}, follow_redirects=True), 3000)
show(c.get('/underwriting'))
