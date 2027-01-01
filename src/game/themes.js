// The kinds of place. Each stretch of a floor belongs to one: what its walls, floors and ceilings are made of, how it is lit, what is built into it
// and what was left there. Beyond the ones written down here the place makes up its own by mixing parts of them (generated themes).
// Surfaces: name -> picture (textures.py), changes, 0 wall / 1 floor / 2 ceiling (for how it ages)
export const SKINS={
  wMint:['officewall',{sat:.25,val:1.25,tint:[.74,.98,.84]},0],wRose:['floral',{sat:.55,val:1.05,tint:[1,.80,.78]},0],wSage:['hotel',{sat:.35,val:1.1,tint:[.72,.90,.70]},0],wNavy:['hotel',{sat:.25,val:.62,tint:[.50,.66,1]},0],wWine:['hotel',{sat:.4,val:.62,tint:[1,.42,.40]},0],
  wTeal:['yellowB',{sat:.12,val:.75,tint:[.42,.92,.92]},0],wOlive:['yellowA',{sat:.65,val:.62,tint:[.86,1,.62]},0],wOrange:['yellowB',{sat:1.05,val:.92,tint:[1.12,.78,.50]},0],wCream:['plaster',{tint:[1,.95,.80]},0],wPeach:['plaster',{tint:[1,.80,.64]},0],wSky:['plaster',{tint:[.66,.84,1]},0],wPale:['plaster',{tint:[.80,.98,.86]},0],
  wGrey:['plaster',{tint:[.72,.73,.74]},0],wLilac:['plaster',{tint:[.84,.78,.98]},0],wNight:['plaster',{tint:[.10,.12,.17]},0],wBlood:['fabric',{size:.7,tint:[.30,.045,.05],sheen:.35},0],wPlum:['fabric',{size:.7,tint:[.22,.08,.20],sheen:.3},0],wBrick:['brick',{sat:.62,val:.92},0],wBrickW:['brick',{sat:.12,val:1.9,tint:[1,.98,.93]},0],wPanel:['panel',{sat:.75},0],
  wPanelD:['panel',{sat:.7,val:.55},0],wPine:['oak',{turn:1,val:1.2,sat:.62},0],wTileW:['whitetile',{},0],wTileG:['whitetile',{tint:[.52,.80,.62]},0],wTileY:['whitetile',{size:.9,tint:[1,.86,.46]},0],wTileP:['whitetile',{tint:[1,.70,.74]},0],wTileD:['darktile',{},0],wConc:['concrete',{},0],wConcD:['concrete',{tint:[.55,.56,.56]},0],wStone:['concrete',{size:3.4,tint:[1.05,.92,.72]},0],
  wBaby:['nursery',{},0],wGarden:['floral',{sat:.8,tint:[.84,1,.80]},0],wOldBlue:['floral',{sat:.2,val:.92,tint:[.64,.80,1]},0],wMetal:['metal',{tint:[.60,.63,.62],size:1.6,spec:.5},0],wSoft:['leather',{size:1.1,tint:[.72,.68,.58],relief:1.4},0],
  gGreen:['plaster',{tint:[.26,.42,.33],relief:.25,spec:.55,dull:-.35},0],gTeal:['plaster',{tint:[.16,.42,.44],relief:.25,spec:.55,dull:-.35},0],gBlue:['plaster',{tint:[.20,.32,.52],relief:.25,spec:.55,dull:-.35},0],gBrown:['plaster',{tint:[.34,.20,.11],relief:.25,spec:.55,dull:-.35},0],gRed:['plaster',{tint:[.50,.10,.08],relief:.25,spec:.55,dull:-.35},0],gYellow:['plaster',{tint:[.80,.58,.16],relief:.25,spec:.55,dull:-.35},0],gGrey:['plaster',{tint:[.42,.44,.45],relief:.25,spec:.55,dull:-.35},0],
  fOak:['parquet',{sat:.8},1],fDark:['parquet',{val:.6,sat:.75},1],fBoard:['deck',{turn:1},1],fLino:['lino',{},1],fLinoG:['lino',{sat:.2,tint:[.62,.92,.72]},1],fLinoR:['lino',{sat:.3,tint:[1,.50,.42]},1],fTerr:['terrazzo',{},1],fTerrG:['terrazzo',{tint:[.72,.90,.80]},1],fMall:['malltile',{},1],fMarb:['malltile',{size:2.4,tint:[1.05,1,.92]},1],fConc:['concrete',{},1],fConcD:['concrete',{tint:[.45,.45,.45]},1],
  fRed:['redcarpet',{sheen:.12,spec:.2},1],fBlue:['redcarpet',{sat:.12,val:.95,tint:[.32,.50,.95],sheen:.12,spec:.2},1],fGreen:['redcarpet',{sat:.12,val:.95,tint:[.34,.66,.38],sheen:.12,spec:.2},1],fBrown:['browncarpet',{sheen:.1,spec:.2},1],fPurple:['redcarpet',{sat:.15,val:.8,tint:[.60,.36,.80],sheen:.12,spec:.2},1],fShop:['shopcarpet',{sheen:.1,spec:.2},1],fHallG:['hallcarpet',{sat:.4,tint:[.70,1,.72],sheen:.1,spec:.2},1],fHallB:['hallcarpet',{sat:.3,tint:[.60,.74,1.1],sheen:.1,spec:.2},1],
  fPink:['redcarpet',{sat:.35,val:1.5,tint:[1,.70,.72],sheen:.12,spec:.2},1],fGreyC:['officecarpet',{tint:[.8,.8,.82],sheen:.08,spec:.2},1],fTileW:['smalltile',{sat:.1,val:1.1},1],fTileB:['darktile',{},1],fAsph:['asphalt',{},1],fGym:['parquet',{size:2.2,val:1.35,sat:.9,dull:-.2},1],fSand:['sand',{},1],
  cPlast:['plaster',{relief:.6},2],cCream:['plaster',{tint:[1,.95,.82],relief:.6},2],cPop:['popcorn',{spec:.1},2],cTileW:['ceiltile',{shift:.305,sat:.35,val:1.15,spec:.2,board:1},2],cDark:['plaster',{tint:[.14,.13,.12],relief:.6},2],cWood:['deck',{val:.8},2],cPine:['oak',{turn:1,val:1.15,sat:.6},2],cConc:['concrete',{tint:[.85,.85,.83]},2],cSky:['plaster',{tint:[.52,.76,1],relief:.5},2],cStain:['ceiltile',{shift:.305,sat:.9,val:.85,tint:[1,.88,.66],spec:.2,board:1},2],cRed:['fabric',{size:.7,tint:[.24,.03,.03]},2] };
export const GLOWS={glowW:[[1,.80,.54],14],glowC:[[.86,.95,1],13],glowN:[[1,.90,.72],14],glowG:[[.75,1,.80],11],glowP:[[1,.72,.79],11],glowB:[[.64,.80,1],11]};
// light colours: the glowing material, and what one square metre of it gives off
const W=['glowW',[10.6,8.7,6.1]],N=['glowN',[11,9.7,7.4]],C=['glowC',[8.8,9.7,10.3]],G=['glowG',[7,9.4,7.4]],P=['glowP',[9.4,6.8,7.4]],B=['glowB',[6,7.6,9.8]];
const cap='trim',bw=['base',.095];
// wain: height, lower wall, rail on top. beams: way (x, y, xy), step in squares, material, width, depth. lamp: kind, colour, step
const T=[
  {n:'The Yellow Rooms',w:'wallA',f:'carpet',c:'ceil',fam:0,wt:0}, {n:'The Yellow Rooms',w:'wallB',f:'carpet',c:'ceil',fam:0,wt:0}, {n:'The Yellow Rooms',w:'wallC',f:'carpet',c:'ceil',fam:0,wt:0},
  {n:'The Hotel',w:'hotelWall',f:'hotelCarpet',c:'plasterW',base:bw,wt:7,by:1,arch:.3,doors:1}, {n:'The Office',w:'officeWall',f:'officeCarpet',c:'officeCeil',base:bw,wt:6,by:2}, {n:'The Bare Rooms',w:'plaster',f:'redCarpet',c:'popcorn',wt:6,by:3},
  {n:'The School',w:'wCream',f:'fLino',c:'cTileW',wain:[1.25,'gGreen','gGreen'],wt:5,sets:['class','class','desks','gym','study','painter','toys']},
  {n:'The Infirmary',w:'wPale',f:'fTerrG',c:'cTileW',wain:[.96,'wTileW','steelP'],lamp:['panel',C],wt:5,sets:['hospital','ward','ward','waiting','bathroom','hospital','office']},
  {n:'The Basement',w:'wConc',f:'fConc',c:'cConc',lamp:['bulb',W,3],pipes:1,beams:['x',4,'wConcD',.3,.26],wt:5,min:1,sets:['storage','storage','laundry','workshop','luggage']},
  {n:'The Den',w:'wPanel',f:'fBrown',c:'cPop',lamp:['down',W,2],wt:5,sets:['living','living','games','reading','music','study']},
  {n:'The Nursery',w:'wBaby',f:'fBlue',c:'cSky',base:['pW',.095],lamp:['globe',N,3],wt:4,sets:['nursery','toys','nursery','birthday','bedroom']},
  {n:'The Empty Mall',w:'wCream',f:'fMall',c:'cPlast',lamp:['down',N,2],col:'round',beams:['xy',4,'cPlast',.42,.24],wt:5,sets:['shop','shop','waiting','arcade','street'],arch:.25},
  {n:'The Loft',w:'wBrick',f:'fBoard',c:'cWood',beams:['x',2,'woodDark',.16,.24],lamp:['bulb',W,3],col:'wood',wt:4,sets:['workshop','painter','living','sewing','music','games']},
  {n:'The Theatre',w:'wBlood',f:'fRed',c:'cDark',base:['trim',.14],lamp:['wall',W,3],col:'round',wt:4,crown:'trim',sets:['class','music','class','waiting'],dim:1},
  {n:'The Bookshop',w:'wCream',f:'fShop',c:'cTileW',col:'brick',base:bw,lamp:['tube',N,3],wt:4,sets:['study','reading','study','shop','reading']},
  {n:'The Apartment',w:'wGarden',f:'fOak',c:'cPlast',base:['pW',.13],crown:'pW',lamp:['globe',N,3],wt:5,arch:.3,sets:['living','dining','kitchen','bedroom','bathroom','reading','sewing']},
  {n:'The Motel',w:'wPeach',f:'fBrown',c:'cPop',base:bw,lamp:['wall',W,3],wt:4,sets:['bedroom','bedroom','bathroom','luggage','waiting'],doors:1},
  {n:'The Washrooms',w:'wTileW',f:'fTileB',c:'cPlast',lamp:['tube',C,2],col:'tile',wt:4,sets:['bathroom','bathroom','laundry','gym']},
  {n:'The Gallery',w:'white2',f:'fConc',c:'cPlast',lamp:['down',N,2],wt:3,sets:['painter','waiting'],big:1},
  {n:'The Chapel',w:'wStone',f:'fBoard',c:'cWood',beams:['x',2,'woodDark',.2,.28],arch:1,col:'round',lamp:['globe',W,3],wt:3,sets:['church','church','study'],dim:1},
  {n:'The Lodge',w:'wPine',f:'fDark',c:'cPine',beams:['x',3,'woodDark',.18,.22],lamp:['globe',W,3],wt:4,sets:['living','games','dining','bedroom','reading']},
  {n:'The Car Park',w:'wConc',f:'fAsph',c:'cConc',beams:['x',4,'cConc',.4,.3],lamp:['tube',C,3],col:'paint',pipes:1,wt:4,min:1,sets:['street','street','storage','workshop']},
  {n:'The Diner',w:'wTeal',f:'fLinoR',c:'cTileW',wain:[1.0,'gRed','chrome'],lamp:['globe',P,2],wt:3,sets:['dining','dining','kitchen','arcade','music']},
  {n:'The Grand Hotel',w:'wSage',f:'fMarb',c:'cCream',wain:[1.05,'wPanelD','trim'],crown:'trim',beams:['xy',3,'cofferWood',.24,.20],lamp:['globe',W,3],col:'round',arch:.6,wt:4,by:1},
  {n:'The Cold Store',w:'wMetal',f:'fTileW',c:'cPlast',lamp:['tube',B,3],wt:2,min:2,sets:['storage','kitchen','storage']},
  {n:'The Blue Hotel',w:'wNavy',f:'fHallB',c:'plasterW',base:['pW',.12],wain:[.95,'pW','pW'],crown:'pW',lamp:['wall',W,2],wt:4,by:1,doors:1,arch:.4},
  {n:'The Red Hotel',w:'wWine',f:'fRed',c:'cCream',wain:[.98,'wPanelD','trim'],lamp:['wall',W,2],wt:4,by:1,doors:1,arch:.4,min:1},
  {n:'The Pink House',w:'wRose',f:'fPink',c:'cPlast',base:['pW',.12],lamp:['globe',N,3],wt:3,by:3},
  {n:'The Station',w:'wTileG',f:'fTerr',c:'cConc',lamp:['tube',N,2],arch:1,col:'tile',wt:4,min:1,sets:['waiting','luggage','waiting','street']},
  {n:'The Lobby',w:'wPanelD',f:'fGreen',c:'cTileW',base:bw,lamp:['down',W,2],col:'round',wt:4,sets:['waiting','reading','office','meeting']},
  {n:'The Sports Hall',w:'wBrickW',f:'fGym',c:'cWood',wain:[1.3,'gBlue','gBlue'],lamp:['panel',C],wt:3,sets:['gym','gym','games','class'],big:1},
  {n:'The Orange Rooms',w:'wOrange',f:'fBrown',c:'cPop',base:['pN',.095],lamp:['globe',W,2],wt:4,by:3},
  {n:'The Soft Rooms',w:'wSoft',f:'fGreyC',c:'cCream',lamp:['down',N,3],wt:2,min:2,sets:['hospital','toys','bedroom']},
  {n:'The Dark Rooms',w:'wNight',f:'fConcD',c:'cDark',lamp:['down',W,4],wt:2,min:2,by:0,dim:1},
  {n:'The Blue Rooms',w:'wOldBlue',f:'fBlue',c:'ceil',wt:4,by:0}, {n:'The Green Rooms',w:'wOlive',f:'fGreen',c:'cStain',wt:4,by:0}, {n:'The Pale Rooms',w:'wMint',f:'fGreyC',c:'cTileW',wt:4,by:2},
  {n:'The Kitchens',w:'wTileY',f:'fLinoG',c:'cPlast',wain:[.9,'gYellow','chrome'],lamp:['tube',N,2],wt:3,sets:['kitchen','kitchen','dining','laundry']},
  {n:'The Lilac Rooms',w:'wLilac',f:'fPurple',c:'cPop',base:['pW',.1],lamp:['wall',P,3],wt:2,min:1,by:3},
  {n:'The Tunnels',w:'wBrick',f:'fConc',c:'cConc',arch:1,lamp:['wall',W,3],pipes:1,wt:3,min:2,sets:['storage','workshop'],dim:1} ];
T.forEach((t,i)=>{t.id=i;t.fam??=i;t.lamp??=['panel'];t.sets??=null});
export const THEMES=T, YELLOW=.40; // share of the ordinary yellow rooms on the first floors
const hash=(x,s)=>{let h=Math.imul(x^s,0x85ebca6b);h^=h>>>13;h=Math.imul(h,0xc2b2ae35);h^=h>>>16;return(h>>>0)/4294967296};
// Themes the place has made up: 1000 and more. Each takes its walls, floor, ceiling, light and buildings from different memories
const made=new Map(), pool=(k)=>[...new Set(T.map(t=>t[k]))];
const WALLS=[...pool('w'),'wGrey','wSky','wPlum','wTileP','wTileD','wConcD','wBaby'],FLOORS=[...pool('f'),'fSand','fHallG','fDark'],CEILS=pool('c').concat('cRed'),GLOSS=['gGreen','gTeal','gBlue','gBrown','gRed','gYellow','gGrey','wPanelD','wPanel','wTileW','wTileG'];
export function themeOf(p){ if(p<T.length)return T[p]; let t=made.get(p); if(t)return t; const u=s=>hash(p,s*7919+13),pick=(l,s)=>l[Math.floor(u(s)*l.length)],a=pick(T,1),b=pick(T,2),c=pick(T,3);
  t={n:'Somewhere mixed up',id:p,fam:p,w:u(4)<.5?a.w:pick(WALLS,5),f:u(6)<.5?b.f:pick(FLOORS,7),c:u(8)<.5?c.c:pick(CEILS,9),lamp:u(10)<.35?['panel']:[pick(['down','tube','globe','bulb','wall'],11),pick([W,N,N,C,G,P,B,W],12),2+Math.floor(u(13)*2)],base:u(14)<.5?[pick(['base','pW','trim','pK','pN'],15),.08+.1*u(16)]:undefined,
    wain:u(17)<.4?[.75+.7*u(18),pick(GLOSS,19),pick(['trim','pW','chrome','base'],20)]:undefined,beams:u(21)<.3?[pick(['x','y','xy'],22),2+Math.floor(u(23)*3),pick(['woodDark','cPlast','wConcD','trim','cofferWood'],24),.16+.2*u(25),.14+.16*u(26)]:undefined,arch:u(27)<.35?u(28):0,crown:u(29)<.25?'pW':undefined,col:pick(['square','round','brick','tile','wood',undefined],30),sets:a.sets||b.sets||c.sets,by:u(31)<.5?0:undefined,doors:u(32)<.12?1:0,pipes:u(33)<.12,dim:u(34)<.12};
  if(made.size>4000)made.clear(); made.set(p,t); return t; }
// Which theme a stretch of a floor gets. u, v: two numbers of its own, fl: how deep it lies. The deeper, the less of the yellow rooms is left
// What is known from the recordings: far more yellow, hardly a room out of mixed parts, and the kinds of place that were seen there
export const LORE={on:false}, SEEN={'The Office':8,'The Bare Rooms':7,'The School':5,'The Infirmary':4,'The Basement':5,'The Den':5,'The Nursery':5,'The Empty Mall':6,'The Hotel':6,'The Motel':3,'The Apartment':6,'The Kitchens':3,'The Station':3,'The Tunnels':2,'The Car Park':3,'The Washrooms':3,'The Gallery':2,'The Dark Rooms':1,'The Blue Rooms':2,'The Sports Hall':2,'The Pale Rooms':4,'The Lodge':1,'The Lobby':2,'The Bookshop':2,'The Diner':2};
const often=t=>LORE.on?SEEN[t.n]??(t.wt?.5:0):t.wt;
export function pickTheme(u,v,fl){ const y=LORE.on?Math.max(.30,.55-.03*Math.abs(fl)):Math.max(.14,YELLOW-.025*Math.abs(fl)),mix=LORE.on?.03:Math.min(.34,.09+.02*Math.abs(fl)); if(u<y){const q=v;return q<.72?0:q<.96?1:2} if(u>1-mix)return 1000+Math.floor(v*1e6); let s=0;for(const t of T)if(!(t.min>Math.abs(fl)))s+=often(t); let k=v*s;for(const t of T){if(t.min>Math.abs(fl))continue;if((k-=often(t))<0)return t.id} return 4; }
