/* test_rank.js — the dictionary-wide antagonist ranking.
 *
 * The ordering rule is the whole feature, so what is pinned here is not a
 * score but the judgements: which compounds may sit at the top, which must
 * be demoted and for what stated reason, and that nothing is silently
 * dropped. Every rule below was written because the first draft of the list
 * got that case wrong.
 */
'use strict';

const fs = require('fs');
const path = require('path');
const AR = require('../armodel.js');
const PR = require('../predict.js');

const SCENE_PATH = path.join(__dirname, '..', 'assets', 'pocket_scene.json');
const TOX_PATH = path.join(__dirname, '..', 'assets', 'tox21_ar.json');

function structureKey(mol) {
  const d = AR.computeDescriptors(mol);
  const fp = AR.morganFingerprint(mol, 2);
  let bits = '';
  for (let i = 0; i < fp.length; i++) if (fp[i]) bits += i + ',';
  return d.formula + '|' + bits;
}

function run() {
  let pass = 0, fail = 0;

  const haveScene = fs.existsSync(SCENE_PATH), haveTox = fs.existsSync(TOX_PATH);
  const scene = haveScene ? JSON.parse(fs.readFileSync(SCENE_PATH, 'utf8')) : null;
  const tox = haveTox ? JSON.parse(fs.readFileSync(TOX_PATH, 'utf8')) : null;
  if (tox) PR.registerMeasured(tox);

  const POT_PATH = path.join(__dirname, '..', 'assets', 'tox21_potency.json');
  const potency = fs.existsSync(POT_PATH)
    ? JSON.parse(fs.readFileSync(POT_PATH, 'utf8')).data : null;
  const SEL_PATH = path.join(__dirname, '..', 'assets', 'selectivity.json');
  const selData = fs.existsSync(SEL_PATH)
    ? JSON.parse(fs.readFileSync(SEL_PATH, 'utf8')).data : null;
  const evidenceFor = (smiles, mol) => {
    const out = { dock: null, tox21: null,
      potencyFor: m => potency
        ? PR.readPotency(potency[AR.structureIdOf(m)] || null) : null,
      selectivityFor: (m, ac) => selData
        ? PR.readSelectivity(selData[AR.structureIdOf(m)] || null, ac) : null };
    if (scene) {
      const st = scene.poses[structureKey(mol)];
      if (st && st.placed) {
        out.dock = { placed: true, affinity: st.aff,
                     ile899: (st.c || []).indexOf('ILE899') >= 0,
                     contacts: st.c || [], hbonds: st.hb || [] };
      }
    }
    if (tox) out.tox21 = tox.calls[AR.structureIdOf(mol)] || null;
    return out;
  };

  const rows = PR.rankAntagonists(evidenceFor);
  const by = {};
  for (const r of rows) by[r.en] = r;
  const bands = {};
  for (const r of rows) bands[r.band] = (bands[r.band] || 0) + 1;
  console.log(`        ${rows.length} antagonist candidates of ${PR.INGREDIENTS.length} ` +
              `(${Object.keys(bands).sort().map(k => k + ' ' + bands[k]).join(', ')})`);

  /* ranks are dense, start at 1, and nothing is dropped on the way */
  let seq = true;
  for (let i = 0; i < rows.length; i++) if (rows[i].rank !== i + 1) seq = false;
  if (seq && rows.length > 40) {
    pass++;
    console.log(`  ok    ${'ranks are 1..N with no gaps'.padEnd(34)} N = ${rows.length}`);
  } else {
    fail++;
    console.log(`  FAIL  ranking is not a dense 1..N sequence (${rows.length} rows)`);
  }

  /* only antagonist calls are listed */
  const strays = rows.filter(r => !r.band || !PR.RANK_BANDS[r.band]);
  if (!strays.length) {
    pass++;
    console.log(`  ok    ${'every row lands in a known band'.padEnd(34)} ${Object.keys(bands).length} bands used`);
  } else { fail++; console.log(`  FAIL  ${strays.length} rows have no band`); }

  /* --- the top of the list must be the real antiandrogens ------------ */
  const topNames = rows.slice(0, 12).map(r => r.en);
  const mustBeTop = ['Bicalutamide', 'Enzalutamide', 'Cyproterone acetate',
                     'Apalutamide', 'Dienogest'];
  const missing = mustBeTop.filter(n => topNames.indexOf(n) < 0);
  if (!missing.length) {
    pass++;
    console.log(`  ok    ${'known antiandrogens lead'.padEnd(34)} ${mustBeTop.length} in the top 12`);
  } else {
    fail++;
    console.log(`  FAIL  missing from the top 12: ${missing.join(', ')}`);
    console.log(`        top 12 was: ${topNames.join(', ')}`);
  }

  /* --- DHEA, and the three answers it got ---------------------------
   *
   * Draft 1 ranked it #1: Tox21 calls it an antagonist. It is an androgen
   * precursor, the structure reads agonist, and the reference set carries
   * it as an AGONIST.
   *
   * Draft 2 made it worse. Badging reference compounds as 문헌 promoted it
   * to #2 wearing a label that reads "the literature calls this an
   * antagonist" - the exact opposite of its reference label.
   *
   * Draft 3, which is this one: the curated label wins outright, so DHEA is
   * an agonist and simply is not an antagonist candidate. Demoting-and-
   * flagging was still answering the wrong question. */
  if (by['DHEA']) {
    fail++;
    console.log(`  FAIL  DHEA is ranked as an antagonist (#${by['DHEA'].rank}); ` +
                'its curated label is agonist and must win');
  } else {
    pass++;
    console.log(`  ok    ${'DHEA is not an antagonist at all'.padEnd(34)} curated label wins`);
  }

  /* --- mechanism blocks keep off-target compounds out ---------------- */
  const blocked = ['Finasteride', 'Dutasteride', 'Retinol', 'Pregnenolone',
                   'Hydrocortisone', 'Prednisolone', 'Dexamethasone'];
  const stillHere = blocked.filter(n => by[n]);
  if (!stillHere.length) {
    pass++;
    console.log(`  ok    ${'off-target mechanisms excluded'.padEnd(34)} ` +
                `${blocked.length} compounds (5AR, GR, RAR)`);
  } else {
    fail++;
    console.log(`  FAIL  still ranked as antagonists: ${stillHere.join(', ')}`);
  }

  /* a reference label pointing the other way always demotes */
  const wrongWay = rows.filter(r => r.curatedLabel && r.curatedLabel !== 'antagonist');
  const promoted = wrongWay.filter(r => r.band === 'high' || r.tier === 'curated');
  if (!promoted.length) {
    pass++;
    console.log(`  ok    ${'opposite reference labels demote'.padEnd(34)} ` +
                `${wrongWay.map(r => r.en + ' (' + r.curatedLabel + ')').join(', ')}`);
  } else {
    fail++;
    console.log(`  FAIL  promoted despite an opposite label: ${promoted.map(r => r.en).join(', ')}`);
  }

  /* --- non-binders are kept but sunk -------------------------------- */
  const fats = ['Palmitic acid', 'Stearic acid', 'Lauric acid', 'Myristic acid'];
  const present = fats.filter(n => by[n]);
  const sunk = present.filter(n => by[n].band === 'low' && by[n].nonBinder &&
                                   by[n].flags.length);
  if (present.length && sunk.length === present.length) {
    pass++;
    console.log(`  ok    ${'non-binders sink with a reason'.padEnd(34)} ${present.length} fatty acids`);
  } else {
    fail++;
    console.log(`  FAIL  fatty acids not demoted: ` +
                present.filter(n => sunk.indexOf(n) < 0)
                       .map(n => n + ' (' + by[n].band + ')').join(', '));
  }

  /* --- a curated reference must not be sold as a prediction ---------- */
  const miscast = rows.filter(r => PR.FUNCTION_CLASS[r.en] === 'antagonist' &&
                                   r.tier !== 'curated');
  if (!miscast.length) {
    const curatedN = rows.filter(r => r.curated).length;
    pass++;
    console.log(`  ok    ${'library entries read as input'.padEnd(34)} ${curatedN} marked 문헌`);
  } else {
    fail++;
    console.log(`  FAIL  curated antagonists shown as predictions: ${miscast.map(r => r.en).join(', ')}`);
  }

  /* every demoted row must say why, and nothing may be flagged silently */
  const silent = rows.filter(r => (r.conflict || r.nonBinder) && !r.flags.length);
  if (!silent.length) {
    const flagged = rows.filter(r => r.flags.length).length;
    pass++;
    console.log(`  ok    ${'every demotion states a reason'.padEnd(34)} ${flagged} rows carry notes`);
  } else {
    fail++;
    console.log(`  FAIL  ${silent.length} rows demoted without a reason`);
  }

  /* --- the ordering rule itself -------------------------------------- */
  const order = { high: 3, medium: 2, low: 1 };
  let monotone = true, within = true;
  for (let i = 1; i < rows.length; i++) {
    if (order[rows[i].band] > order[rows[i - 1].band]) monotone = false;
    if (rows[i].band === rows[i - 1].band && rows[i].pKi > rows[i - 1].pKi + 1e-9) within = false;
  }
  if (monotone && within) {
    pass++;
    console.log(`  ok    ${'band first, then potency'.padEnd(34)} holds across all ${rows.length}`);
  } else {
    fail++;
    console.log(`  FAIL  ordering broken (band monotone ${monotone}, pKi within band ${within})`);
  }

  /* a compound ranked here must agree with what its own lookup shows */
  let drift = 0;
  for (const r of rows.slice(0, 25)) {
    const mol = AR.parseSmiles(r.smiles);
    const single = PR.predict(r.smiles, evidenceFor(r.smiles, mol));
    if (single.functionCall.label !== 'antagonist' ||
        Math.abs(single.pKi - r.pKi) > 1e-9) drift++;
  }
  if (!drift) {
    pass++;
    console.log(`  ok    ${'ranking matches single lookup'.padEnd(34)} top 25 re-checked`);
  } else {
    fail++;
    console.log(`  FAIL  ${drift} of the top 25 disagree with their own lookup`);
  }

  /* --- measured potency, used where it earns its place ---------------
   *
   * These screens report AC50 and efficacy, not just a call, which gives
   * the tool the only efficacy-adjacent number it has. Two things are done
   * with it and one deliberately is not.
   *
   * Not done: using the sign of the antagonist-mode efficacy as the
   * functional call. Measured over the 20 labelled compounds that have a
   * value, "negative efficacy means antagonist" scores 14/20, because 5 of
   * 8 known agonists also pull the signal down when co-treated with a
   * reference agonist.
   *
   * Done: the viability margin, which replaces a binary cytotoxic flag
   * that was shown and never acted on, and the case where a compound
   * activates the receptor far more potently than it silences it. */
  console.log('\n  measured potency');
  if (potency) {
    const cyto = rows.filter(r => r.cytoMeasured);
    const agoStronger = rows.filter(r => r.agonistStronger);
    console.log(`        ${cyto.length} flagged on viability margin, ` +
                `${agoStronger.length} on agonist-mode dominance`);

    /* alfatradiol is the case that motivated it: agonist AC50 1.08 uM at
       +96.5% efficacy against an antagonist AC50 of 44.9 uM, and a
       viability margin of 0.82 - the cells die first. It was sitting in
       the 우선 확인 band as a predicted antagonist. */
    const alf = by['Alfatradiol'];
    if (!alf || alf.band === 'low') {
      pass++;
      console.log(`  ok    ${'alfatradiol sinks on measurement'.padEnd(34)} ` +
                  `${alf ? alf.band : 'absent'}`);
    } else {
      fail++;
      console.log(`  FAIL  alfatradiol is ${alf.band} despite margin 0.82 ` +
                  'and a 40x more potent agonist AC50');
    }

    /* but a curated antagonist is not overruled by two AC50s: spironolactone
       antagonises AR and agonises the progesterone receptor, and both
       screens see it */
    for (const name of ['Spironolactone', 'Drospirenone']) {
      const r = by[name];
      if (!r) { fail++; console.log(`  FAIL  ${name} dropped out of the list`); continue; }
      if (r.band === 'low') {
        fail++;
        console.log(`  FAIL  ${name} sank to 낮음 — a curated antagonist label ` +
                    'must outrank an inference from two AC50s');
      } else if (r.agonistStronger && !r.flags.length) {
        fail++;
        console.log(`  FAIL  ${name} disagrees with the assay and says nothing`);
      } else {
        pass++;
        console.log(`  ok    ${(name + ' keeps its band').padEnd(34)} ` +
                    `#${r.rank} ${r.band}${r.agonistStronger ? ', disagreement shown' : ''}`);
      }
    }

    /* every potency-driven demotion must state its number */
    const silent = cyto.concat(agoStronger).filter(r => !r.flags.length);
    if (!silent.length) {
      pass++;
      console.log(`  ok    ${'potency demotions cite the AC50'.padEnd(34)} ` +
                  `${cyto.length + agoStronger.length} rows`);
    } else {
      fail++;
      console.log(`  FAIL  ${silent.length} demoted without citing a number`);
    }
  } else {
    console.log('  note  no potency table in this checkout, skipping');
  }

  /* --- selectivity: is this actually an AR drug? --------------------
   *
   * AR shares a pocket lineage with GR, PR and MR, and this list ranked
   * AR antagonists without ever asking what else they hit. Six of its own
   * top twelve are progestins or an MR antagonist, and every usable
   * flavonoid hit is measured more potent at ER-alpha than at AR in the
   * same Tox21 platform - daidzein 3.9 uM at ER against 33.0 at AR. An
   * anti-androgen product built on those is an oestrogenic exposure
   * first. */
  console.log('\n  cross-receptor selectivity');
  if (selData) {
    const erWin = rows.filter(r => r.erStronger);
    if (erWin.length >= 10) {
      pass++;
      console.log(`  ok    ${'ER dominance is detected'.padEnd(34)} ${erWin.length} compounds`);
    } else {
      fail++;
      console.log(`  FAIL  only ${erWin.length} flagged as ER-dominant — check the table`);
    }

    /* the flavonoids must not sit in the top band on an AR list */
    const flav = ['Genistein', 'Daidzein', 'Apigenin', 'Kaempferol'];
    const stillTop = flav.filter(n => by[n] && by[n].band === 'high');
    if (!stillTop.length) {
      pass++;
      console.log(`  ok    ${'phytoestrogens leave the top band'.padEnd(34)} ` +
                  flav.filter(n => by[n]).map(n => n + ' ' + by[n].band).join(', '));
    } else {
      fail++;
      console.log(`  FAIL  still 우선 확인 despite being stronger at ER: ${stillTop.join(', ')}`);
    }

    /* but the real antiandrogens are ER-inactive and must not be touched */
    for (const name of ['Bicalutamide', 'Cyproterone acetate']) {
      const r = by[name];
      if (!r) continue;
      if (!r.erStronger && r.band === 'high') {
        pass++;
        console.log(`  ok    ${(name + ' is AR-selective').padEnd(34)} ER-inactive, band kept`);
      } else {
        fail++;
        console.log(`  FAIL  ${name}: erStronger=${r.erStronger}, band=${r.band}`);
      }
    }

    /* a curated label still outranks the ER flag */
    const flu = by['Flutamide'];
    if (flu && flu.band === 'high' && flu.erStronger && flu.flags.length) {
      pass++;
      console.log(`  ok    ${'curated beats the ER flag'.padEnd(34)} flutamide keeps #${flu.rank}, flagged`);
    } else if (flu) {
      fail++;
      console.log(`  FAIL  flutamide band=${flu.band}, erStronger=${flu.erStronger} — ` +
                  'a curated antagonist should keep its band and carry the note');
    }
  } else {
    console.log('  note  no selectivity table in this checkout, skipping');
  }

  console.log(`\n  rank: ${pass} passed, ${fail} failed`);
  return fail;
}

if (require.main === module) process.exit(run() ? 1 : 0);
module.exports = { run: run };
