"""Run python generate_w3_city.py to rebuild w3/city.json and city.svg."""
import json
from html import escape
from pathlib import Path
from random import Random

ROOT = Path(__file__).resolve().parent
SEED = 560059
TAGS = ('cafe', 'movie', 'park', 'gaming', 'food', 'shopping')
COLORS = ('#965028', '#8148b5', '#167349', '#c32f62', '#b44015', '#235db7')
# Each neighbourhood has one venue of each kind. Hours are half-open slot indices.
NAMES = (
    ('Bean', 'Brew', 'Filter', 'Roast', 'Drip', 'Cup', 'Chai', 'Toast', 'Latte', 'Bake'),
    ('Talkies', 'Screen', 'Cinema', 'Films', 'Reel', 'Studio', 'Movies', 'Max', 'Cine', 'Pix'),
    ('Park', 'Grove', 'Lawns', 'Lake', 'Garden', 'Woods', 'Trail', 'Green', 'Pond', 'Walk'),
    ('Karting', 'Arcade', 'Bowling', 'Go Karts', 'VR Den', 'Karting', 'Arcade', 'Bowling', 'Go Karts', 'Laser Tag'),
    ('Dosa', 'Kitchen', 'Biryani', 'Grill', 'Tiffin', 'Meals', 'Pizza', 'Noodles', 'Thali', 'Diner'),
    ('Mall', 'Market', 'Mall', 'Bazar', 'Mall', 'Galleria', 'Mall', 'Plaza', 'Mall', 'Market'),
)
AREAS = ('Silk', 'Rain', 'Mango', 'Pearl', 'Sky', 'Palm', 'Lotus', 'Cedar', 'Jade', 'Sun')
PRICES = ((100, 150, 200, 250, 300), (180, 230, 280, 350, 400), (0, 0, 20, 30, 50),
          (500, 200, 350, 650, 400, 550, 250, 300, 700, 450),
          (100, 150, 200, 250, 300, 400), (0, 50, 100, 150))
HOURS = ((14,42), (18,46), (10,36), (20,44), (16,44), (20,44))
METRO = tuple(range(60,75,2))


# A colony has one residential address followed by four venue addresses.
BLOCKS = (
    (15,0,1,2,16), (45,17,30,31,32), (61,46,47,60,62),
    (33,3,4,18,19), (35,5,20,34,50), (49,48,63,64,65),
    (21,6,7,8,36), (22,23,37,38,53), (51,52,66,67,68),
    (10,9,11,24,25), (39,54,55,69,70), (40,26,41,56,71),
    (27,42,57,58,72), (28,12,13,14,29), (43,44,59,73,74),
    (77,75,76,91,92), (106,90,105,107,122), (120,121,135,136,137),
    (80,78,79,94,95), (108,93,109,110,123), (124,125,138,139,140),
    (96,81,82,83,97), (111,98,112,113,126), (143,127,128,141,142),
    (114,84,85,86,99), (144,100,115,129,130), (145,101,116,131,146),
    (133,87,88,103,118), (147,102,117,132,148), (149,89,104,119,134),
)
COLONIES = (
    'Weaver Colony','Silk Nagar','Loom Layout',
    'Monsoon Park','Rain Colony','Cloud Layout',
    'Mango Enclave','Orchard Nagar','Amra Colony',
    'Pearl Heights','Shell Colony','Bay Layout',
    'Kite Nagar','Sky Colony','Horizon Park',
    'Palm Layout','Coconut Grove','Breeze Colony',
    'Lotus Colony','Petal Nagar','Lily Layout',
    'Cedar Colony','Pine Enclave','Forest Layout',
    'Jade Nagar','Emerald Park','Mint Colony',
    'Dawn Layout','Sun Colony','Surya Nagar',
)
EAST_WEST = ('Canopy Road','Market Road','Museum Street','College Road','Station Road',
             'Garden Road','Lake Road','Mill Street','South Avenue','Orchard Road')
NORTH_SOUTH = ('West End Road','Silk Main','Loom Street','Gulmohar Road','Lotus Main',
               'Temple Road','Cedar Street','Central Main','Mango Lane','Library Road',
               'Pearl Main','Jade Street','Stadium Road','Sky Main','East End Road')
NEW = (
    ('Bun & Co','Steam Cup','Kapi Lab','Oven Nine','Cloud Tea','Bean Bay','Sip House','Cafe Fern','Choco Mug','Daybreak'),
    ('Silk View','Iris Films','Late Show','Star Cine','Sky View','Palm Reel','Lens Hall','Ember Cine','Jade Screen','Sun House'),
    ('Elm Park','Rain Pond','Fig Grove','Pearl Lawn','Kite Park','Palm Lake','Lily Pond','Pine Trail','Jade Grove','Sun Field'),
    ('Laser Lab','Pit Lane','VR Hub','Clue Room','Ten Pins','Pixel Den','Kart Loop','Game Box','Cue Club','Race Lane'),
    ('Roll Stop','Idli Hut','Wok Time','Bowl Bar','Bun Grill','Fish Fry','Spice Pot','Rice Room','Chaat Hub','Pasta Lab'),
    ('Silk Yard','Rain Mall','Mango Row','Pearl Mall','Sky Mart','Palm Plaza','Lotus Mart','Cedar Mall','Jade Yard','Sun Plaza'),
)


def add_detail(nodes, edges, spots):
    from itertools import permutations
    for e in edges:
        a,b=e['from'], e['to']
        if e['mode']=='metro':
            road='Violet Line'
        elif b-a==1:
            road=EAST_WEST[a//15]
        elif b-a==15:
            road=NORTH_SOUTH[a%15]
        else:
            road=('West' if a%15==2 else 'East')+' Link '+str(a//15+1)
        e['road']=road
    for index,block in enumerate(BLOCKS):
        for i in block:
            r,c=divmod(i,15)
            node=nodes[i]
            node.update(colony=COLONIES[index],district=AREAS[index//3],
                        road=EAST_WEST[r],cross=NORTH_SOUTH[c],
                        address=f'{i+1}, {EAST_WEST[r]}, {COLONIES[index]}',
                        roads=sorted({e['road'] for e in edges if i in (e['from'],e['to'])}))
            if i in METRO:
                node['station']=COLONIES[index]+' Metro'
            if node['kind']=='home':
                node['name']=COLONIES[index]+' Home'
    for zone in range(10):
        cells=[i for block in BLOCKS[3*zone:3*zone+3] for i in block[1:]]
        vacancies=[i for i in cells if nodes[i]['kind']=='junction']
        previous=[s for s in spots if s['nodeId'] in cells]
        def repeats(order):
            tags=[s['tags'][0] for s in previous]+[TAGS[j] for j in order]
            ids=[s['nodeId'] for s in previous]+vacancies
            return sum(tags[m]==tags[n] and nodes[ids[m]]['colony']==nodes[ids[n]]['colony']
                       for m in range(12) for n in range(m))
        order=min(permutations(range(6)),key=repeats)
        for i,j in zip(vacancies,order):
            nodes[i]['kind']='spot'
            start,end=HOURS[j]
            price=PRICES[j][(zone+2)%len(PRICES[j])]
            if j==3:
                price=(400,600,350,550,320,250,650,200,180,550)[zone]
            spots.append(dict(id=len(spots),nodeId=i,name=NEW[j][zone],tags=[TAGS[j]],
                              priceLevel=price,opensAt=start+(zone%3),closesAt=end))
    for s in spots:
        n=nodes[s['nodeId']]
        for key in ('colony','district','road','cross','address'):
            s[key]=n[key]
        n['name']=s['name']
        if s['tags'][0]=='gaming':
            s['activity']=next((word for word,keys in (
                ('Go-karting',('Kart','Pit Lane','Race Lane')),('Bowling',('Bowling','Ten Pins')),
                ('Laser tag',('Laser',)),('Virtual reality',('VR',)),('Escape room',('Clue',)),
                ('Billiards',('Cue',))) if any(k in s['name'] for k in keys)), 'Arcade')


def generate():
    rng = Random(SEED)
    nodes, edges, spots = [], [], []
    for i in range(150):
        row, col = divmod(i,15)
        nodes.append(dict(id=i, x=92+col*120+rng.randint(-8,8),
                          y=178+row*94+rng.randint(-7,7), kind='junction'))
    for zone in range(10):
        top, left = 5*(zone//5), 3*(zone%5)
        cells = [r*15+c for r in range(top,top+5) for c in range(left,left+3)
                 if r*15+c not in METRO]
        rng.shuffle(cells)
        for i in cells[6:9]:
            nodes[i]['kind'] = 'home'
        for j, tag in enumerate(TAGS):
            u = cells[j]
            nodes[u]['kind'] = 'spot'
            start, end = HOURS[j]
            price = PRICES[j][zone] if j==3 else rng.choice(PRICES[j])
            spots.append(dict(id=len(spots),nodeId=u,name=AREAS[zone]+' '+NAMES[j][zone],
                              tags=[tag],priceLevel=price,opensAt=start+rng.randrange(3),
                              closesAt=end+rng.randrange(3)))

    def link(a,b,mode):
        if mode == 'walk':
            time, fare = rng.randint(7,13), 0
        elif mode == 'bus':
            time, fare = rng.randint(4,7), rng.choice((5,8,10))
        else:
            time, fare = 2, 3
        edges.append({'from':a,'to':b,'minutes':time,'costRs':fare,'mode':mode})

    # A complete orthogonal grid guarantees a connected network for every seed.
    for i in range(150):
        r,c = divmod(i,15)
        if c<14:
            link(i,i+1,'bus' if r in (1,6,8) else 'walk')
        if r<9:
            link(i,i+15,'bus' if c in (1,4,7,10,13) else 'walk')
    for r in range(9):
        for c in (2,11):
            i = r*15+c
            link(i,i+16,'bus')
    for a,b in zip(METRO,METRO[1:]):
        link(a,b,'metro')
    add_detail(nodes,edges,spots)
    return dict(nodes=nodes,edges=edges,spots=spots)


def svg(city):
    nodes=city['nodes']
    doc=['<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1864 1160" width="1864" height="1160">',
         '<title>Bengaluru simulated hangout network</title>',
         '<rect width="100%" height="100%" fill="#f7f8f4"/>',
         '<g font-family="DejaVu Sans,Arial,sans-serif">']

    def text(x,y,value,size=14,color='#17362d',bold=False,align='middle'):
        doc.append(f'<text x="{x}" y="{y}" text-anchor="{align}" font-size="{size}" '
                   f'font-weight="{700 if bold else 500}" fill="{color}">{escape(str(value))}</text>')

    text(38,49,'Bengaluru  /  Simulated hangout network',30,bold=True,align='start')
    text(38,83,'150 nodes   ·   300 two-way connections   ·   120 venues   ·   Prices per person',16,align='start')
    for j,label in enumerate(('Cafés','Cinemas','Parks','Gaming','Food','Shopping')):
        x=898+157*j
        doc.append(f'<circle cx="{x}" cy="55" r="8" fill="{COLORS[j]}"/>')
        text(x+16,61,label,17,COLORS[j],True,'start')
    doc.append('<rect x="22" y="114" width="1820" height="966" rx="22" fill="#e8efe9"/>')
    for mode,color,width in [('walk','#a0b5a9',2),('bus','#569ab8',4),('metro','#783fb4',9)]:
        for e in city['edges']:
            if e['mode']!=mode:
                continue
            a,b=nodes[e['from']],nodes[e['to']]
            doc.append(f'<path d="M{a["x"]} {a["y"]} L{b["x"]} {b["y"]}" '
                       f'stroke="{color}" stroke-width="{width}" stroke-linecap="round">'
                       f'<title>{escape(e["road"])} · {mode} · {e["minutes"]} min · ₹{e["costRs"]}</title></path>')
    at=[None]*len(nodes)
    for s in city['spots']:
        at[s['nodeId']]=s
    for node in nodes:
        x,y,i=node['x'],node['y'],node['id']
        s=at[i]
        if s:
            doc.append(f'<g><title>{escape(s["address"])} · {escape(s["cross"])}</title>')
            color=COLORS[TAGS.index(s['tags'][0])]
            doc.append(f'<rect x="{x-51}" y="{y-21}" width="102" height="42" rx="10" fill="{color}"/>')
            text(x,y-3,s['name'],11,'white',True)
            text(x,y+13,f'#{i}  ·  ₹{s["priceLevel"]}',11,'white')
            doc.append('</g>')
        else:
            home=node['kind']=='home'
            color='#174438' if home else '#783fb4' if i in METRO else '#71897c'
            doc.append(f'<circle cx="{x}" cy="{y}" r="{17 if home else 14}" '
                       f'fill="{color if home else "white"}" stroke="{color}" stroke-width="2"/>')
            text(x,y+4,i,11,'white' if home else color,True)
    for j,(label,color) in enumerate((('Walk','#789488'),('Bus','#4086a6'),('Metro','#783fb4'))):
        x=43+j*160
        doc.append(f'<path d="M{x} 1120h45" stroke="{color}" stroke-width="5"/>')
        text(x+56,1125,label,16,align='start')
    text(545,1125,'Dark circles = homes     /     # = node ID     /     Hover for street details',16,align='start')
    text(1815,1125,'All travel times and prices are simulated.',15,align='end')
    return '\n'.join(doc+['</g></svg>'])


if __name__=='__main__':
    city=generate()
    (ROOT/'w3'/'city.json').write_text(json.dumps(city,indent=2)+'\n',encoding='utf8')
    (ROOT/'city.svg').write_text(svg(city),encoding='utf8')
