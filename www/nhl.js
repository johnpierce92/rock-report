/* The Rock Report: data layer.
   In the Android app, requests go straight to the NHL's public API (the app's native
   HTTP layer is not limited by browser cross-site rules). On the web, the same data
   comes from data.json and live.json, which a scheduled job builds from the same API. */
(function () {
  const API = 'https://api-web.nhle.com/v1/';
  const SITE = 'https://www.nhl.com';
  const TEAM = 'NJD';
  const NATIVE = !!(window.Capacitor && window.Capacitor.isNativePlatform && window.Capacitor.isNativePlatform());

  const nm = d => (d && typeof d === 'object') ? (d.default || '') : (d || '');
  const sleep = ms => new Promise(r => setTimeout(r, ms));

  async function get(path, tries = 3) {
    for (let i = 0; ; i++) {
      try {
        const r = await fetch(API + path, { cache: 'no-store' });
        if (!r.ok) throw new Error('HTTP ' + r.status + ' for ' + path);
        return await r.json();
      } catch (e) {
        if (i >= tries - 1) throw e;
        await sleep(1500 * (i + 1));
      }
    }
  }

  async function pool(items, n, fn) {
    const out = new Array(items.length);
    let next = 0;
    await Promise.all(Array.from({ length: Math.min(n, items.length) }, async () => {
      while (next < items.length) {
        const i = next++;
        try { out[i] = await fn(items[i]); } catch { out[i] = null; }
      }
    }));
    return out;
  }

  const frac = s => { const m = String(s ?? '').split('/'); return m.length === 2 ? [+m[0] || 0, +m[1] || 0] : [0, 0]; };
  const plabel = pd => (pd && (pd.periodType === 'OT' || pd.periodType === 'SO')) ? pd.periodType : String(pd && pd.number);

  function trimGame(g) {
    const home = g.homeTeam.abbrev === TEAM;
    const us = home ? g.homeTeam : g.awayTeam, them = home ? g.awayTeam : g.homeTeam;
    const o = {
      id: g.id, date: g.gameDate, start: g.startTimeUTC, type: g.gameType, state: g.gameState,
      sched: g.gameScheduleState || 'OK', home,
      opp: { abbrev: them.abbrev, name: nm(them.commonName), place: nm(them.placeName) },
      venue: nm(g.venue),
      tv: (g.tvBroadcasts || []).filter(b => b.countryCode === 'US').map(b => b.network),
      link: g.gameCenterLink ? SITE + g.gameCenterLink : null,
      tickets: g.ticketsLink || null,
    };
    if ('score' in us) {
      o.gf = us.score; o.ga = them.score;
      const lp = (g.gameOutcome && g.gameOutcome.lastPeriodType) || (g.periodDescriptor && g.periodDescriptor.periodType) || 'REG';
      o.ended = lp;
      if (g.gameState === 'OFF' || g.gameState === 'FINAL') o.result = o.gf > o.ga ? 'W' : ({ OT: 'OTL', SO: 'SOL' }[lp] || 'L');
      const ws = g.winningGoalScorer;
      if (ws) o.winGoal = nm(ws.firstInitial) + ' ' + nm(ws.lastName);
    }
    return o;
  }

  async function gameDetail(game) {
    const [rr, ld] = await Promise.all([get(`gamecenter/${game.id}/right-rail`), get(`gamecenter/${game.id}/landing`)]);
    const us = game.home ? 'homeValue' : 'awayValue', them = game.home ? 'awayValue' : 'homeValue';
    const st = Object.fromEntries((rr.teamGameStats || []).map(s => [s.category, s]));
    const v = (c, side) => st[c] ? st[c][side] : null;
    const [ppG, ppO] = frac(v('powerPlay', us)), [ppGA, ppOA] = frac(v('powerPlay', them));
    const d = { sogF: v('sog', us), sogA: v('sog', them), ppG, ppO, ppGA, ppOA, pts: {}, goals: [], stars: [] };
    for (const per of ((ld.summary || {}).scoring || [])) {
      const pd = per.periodDescriptor || {};
      for (const g of (per.goals || [])) {
        const team = nm(g.teamAbbrev);
        d.goals.push({
          p: plabel(pd), t: g.timeInPeriod, team,
          who: nm(g.name) || (nm(g.firstName) + ' ' + nm(g.lastName)),
          n: g.goalsToDate, str: g.strength, mod: g.goalModifier,
          ast: (g.assists || []).map(a => nm(a.name)),
          score: `${g.awayScore}-${g.homeScore}`,
        });
        if (team === TEAM && pd.periodType !== 'SO') {
          (d.pts[g.playerId] = d.pts[g.playerId] || [0, 0])[0]++;
          for (const a of (g.assists || [])) (d.pts[a.playerId] = d.pts[a.playerId] || [0, 0])[1]++;
        }
      }
    }
    d.stars = ((ld.summary || {}).threeStars || []).map(s => ({ n: s.star, who: nm(s.name), team: s.teamAbbrev }));
    return d;
  }

  const person = (p, bio) => {
    const o = { id: p.playerId || p.id, first: nm(p.firstName), last: nm(p.lastName), pos: p.positionCode };
    if (bio) Object.assign(o, {
      num: p.sweaterNumber, shoots: p.shootsCatches, ht: p.heightInInches, wt: p.weightInPounds, born: p.birthDate,
      from: [nm(p.birthCity), nm(p.birthStateProvince), p.birthCountry].filter(Boolean).join(', '),
    });
    return o;
  };
  const pick = (p, keys) => Object.fromEntries(keys.map(k => [k, p[k]]));

  const DKEY = 'rr-details-v1';
  function loadDetails() { try { return JSON.parse(localStorage.getItem(DKEY)) || {}; } catch { return {}; } }
  function saveDetails(d) { try { localStorage.setItem(DKEY, JSON.stringify(d)); } catch { } }

  /* Build the same data object that devils_fetch.py writes to data.json. */
  async function buildFromNHL() {
    const [sched, stats, standings, roster] = await Promise.all([
      get(`club-schedule-season/${TEAM}/now`), get(`club-stats/${TEAM}/now`), get('standings/now'), get(`roster/${TEAM}/current`),
    ]);
    const games = sched.games.filter(g => g.gameType === 2 || g.gameType === 3).map(trimGame);
    const done = games.filter(g => g.result);
    const cache = loadDetails(), details = {};
    const missing = done.filter(g => !cache[g.id]);
    const got = await pool(missing, 6, gameDetail);
    missing.forEach((g, i) => { if (got[i]) cache[g.id] = got[i]; });
    done.forEach(g => { if (cache[g.id]) details[g.id] = cache[g.id]; });
    saveDetails(details);
    const rows = standings.standings.map(r => ({
      abbrev: nm(r.teamAbbrev), name: nm(r.teamName), short: nm(r.teamCommonName), conf: r.conferenceName, div: r.divisionName,
      gp: r.gamesPlayed, w: r.wins, l: r.losses, otl: r.otLosses, pts: r.points, gf: r.goalFor, ga: r.goalAgainst,
      l10: `${r.l10Wins}-${r.l10Losses}-${r.l10OtLosses}`, streak: `${r.streakCode || ''}${r.streakCount || ''}`,
      divSeq: r.divisionSequence, confSeq: r.conferenceSequence, leagueSeq: r.leagueSequence, wcSeq: r.wildcardSequence || 0,
    }));
    const skaters = (stats.skaters || []).map(p => Object.assign(person(p), pick(p, ['gamesPlayed', 'goals', 'assists', 'points', 'plusMinus',
      'powerPlayGoals', 'gameWinningGoals', 'shots', 'shootingPctg', 'avgTimeOnIcePerGame'])));
    const goalies = (stats.goalies || []).map(p => Object.assign(person(p), { pos: 'G' }, pick(p, ['gamesPlayed', 'gamesStarted', 'wins', 'losses',
      'overtimeLosses', 'goalsAgainstAverage', 'savePercentage', 'shotsAgainst', 'saves', 'shutouts'])));
    return {
      generatedAt: new Date().toISOString(), team: TEAM, games, details, standings: rows, skaters, goalies,
      roster: Object.fromEntries(['forwards', 'defensemen', 'goalies'].map(k => [k, (roster[k] || []).map(p => person(p, true))])),
    };
  }

  /* One look at a game, in the same shape live.py writes. */
  async function liveFromNHL(gameId) {
    const g = await get(`gamecenter/${gameId}/landing`, 2);
    const home = g.homeTeam.abbrev === TEAM;
    const us = home ? g.homeTeam : g.awayTeam, them = home ? g.awayTeam : g.homeTeam;
    const pd = g.periodDescriptor || {}, clock = g.clock || {};
    const goals = [];
    for (const per of ((g.summary || {}).scoring || [])) {
      for (const x of (per.goals || [])) {
        goals.push({
          p: plabel(per.periodDescriptor), t: x.timeInPeriod, team: nm(x.teamAbbrev),
          who: nm(x.name) || (nm(x.firstName) + ' ' + nm(x.lastName)), str: x.strength, mod: x.goalModifier,
          us: home ? x.homeScore : x.awayScore, them: home ? x.awayScore : x.homeScore,
        });
      }
    }
    return {
      gameId: g.id, team: TEAM, state: g.gameState, sched: g.gameScheduleState || 'OK', start: g.startTimeUTC, home,
      opp: { abbrev: them.abbrev, name: nm(them.commonName), place: nm(them.placeName) },
      us: { score: us.score ?? null, sog: us.sog ?? null }, them: { score: them.score ?? null, sog: them.sog ?? null },
      period: pd.number ?? null, ptype: pd.periodType ?? null, clock: clock.timeRemaining ?? null,
      intermission: !!clock.inIntermission, goals, updatedAt: new Date().toISOString(),
    };
  }

  /* Web version: data files live on the repository's "data" branch and are read through
     GitHub's API (fresh within seconds; unchanged files come back as cheap "not modified"
     answers). Without that setting, e.g. when testing locally, they are read next to the page. */
  const DATA = (document.querySelector('meta[name=rr-data]') || {}).content || '';
  async function getJSON(name) {
    const r = DATA
      ? await fetch(DATA.replace('{file}', name), { cache: 'no-cache', headers: { Accept: 'application/vnd.github.raw+json' } })
      : await fetch(name + '?t=' + Date.now(), { cache: 'no-store' });
    if (!r.ok) throw new Error('HTTP ' + r.status);
    return r.json();
  }

  window.RR = {
    NATIVE,
    /* Season data: built live in the app, read from data.json on the web. */
    loadData: () => NATIVE ? buildFromNHL() : getJSON('data.json'),
    /* Live game: read straight from the NHL in the app, from live.json on the web. */
    loadLive: gameId => NATIVE ? liveFromNHL(gameId) : getJSON('live.json'),
    livePollMs: NATIVE ? 15000 : 30000,
  };
})();
