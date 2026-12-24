// Usage: node scan_notes.cjs <song folder>
// Same output as tools/scan-chart/scan.cjs --notes, except:
//  - the chart file is picked the way scan-chart/Clone Hero picks it (notes.mid preferred over notes.chart),
//  - the song.ini chart modifiers (hopo_frequency, eighthnote_hopo, sustain_cutoff_threshold, chord_snap_threshold,
//    multiplier_note, song_length, pro_drums, five_lane_drums) are passed to parseChartFile,
//  - each note also carries msLength, and the top level carries delay / chart_offset / chartFile,
//  - each track also carries its star power phrases and solo sections (starPower, solos: tick, length, ms, msLength),
//  - each track also carries its hash, scan-chart's calculateTrackHash (the hash Chorus Encore gives a track: the
//    resolution, tempos, time signatures, star power, solos, flex lanes, drum fills and every note's tick, length,
//    type and flags) of this parse,
//  - the drums are printed as heard. In a disco-flip section (`[mix 3 drums0d]`) the human writes the hi-hat red and
//    the snare yellow, and scan-chart gives the notes as written with the flag `disco`: here that red is the
//    yellow cymbal and that yellow (tom or cymbal) the red drum, `rawType` and `rawFlags` keep what was written, and
//    the track's discoFlipped counts such notes. `discoNoflip` notes are already as heard. The hash is the raw parse's.
// Sections, lyrics and vocal tracks are NOT printed.
// scan-chart is the one installed in tools/scan-chart, or beside $SONGCHARTER_SCAN_CHART (a scan.cjs) when it is set.
const path = require('path'), fs = require('fs');
const base = process.env.SONGCHARTER_SCAN_CHART ? path.resolve(path.dirname(process.env.SONGCHARTER_SCAN_CHART))
  : path.join(__dirname, '..', '..', 'tools', 'scan-chart');
const sc = require(path.join(base, 'node_modules', 'scan-chart'));
const dir = process.argv[2];
const files = fs.readdirSync(dir).filter(f => fs.statSync(path.join(dir, f)).isFile())
  .map(f => ({ fileName: f, data: new Uint8Array(fs.readFileSync(path.join(dir, f))) }));
const r = sc.scanChartFolder(files);
const nd = r.notesData;
const out = {
  playable: r.playable,
  folderIssues: r.folderIssues, metadataIssues: r.metadataIssues,
  instruments: nd && nd.instruments, drumType: nd && nd.drumType,
  chartIssues: nd && nd.chartIssues, noteCounts: nd && nd.noteCounts,
  tempoMarkerCount: nd && nd.tempoMarkerCount, effectiveLength: nd && nd.effectiveLength,
  delay: r.delay, chart_offset: r.chart_offset,
};
const isChart = f => /^notes\.(chart|mid)$/i.test(f.fileName);
const cands = files.filter(f => /\.(chart|mid)$/i.test(f.fileName))
  .sort((a, b) => (isChart(b) - isChart(a)) || ((/\.mid$/i.test(b.fileName)) - (/\.mid$/i.test(a.fileName))));
if (cands.length) {
  const chartFile = cands[0];
  const mods = {};
  for (const k of ['song_length', 'hopo_frequency', 'eighthnote_hopo', 'multiplier_note', 'sustain_cutoff_threshold',
                   'chord_snap_threshold', 'five_lane_drums', 'pro_drums']) if (r[k] !== undefined && r[k] !== null) mods[k] = r[k];
  out.chartFile = chartFile.fileName; out.iniChartModifiers = mods;
  try {
    const p = sc.parseChartFile(chartFile.data, /\.mid$/i.test(chartFile.fileName) ? 'mid' : 'chart', mods);
    const types = Object.fromEntries(Object.entries(sc.noteTypes).map(([k, v]) => [v, k]));
    const flags = n => Object.entries(sc.noteFlags).filter(([, v]) => v && (n & v)).map(([k]) => k);
    const swap = { redDrum: ['yellowDrum', ['cymbal']], yellowDrum: ['redDrum', ['tom']] };
    const heard = n => {
      if (!n.flags.includes('disco') || !swap[n.type]) return n;
      const [type, kind] = swap[n.type];
      const kept = n.flags.filter(f => !['disco', 'tom', 'cymbal'].includes(f));
      return { ...n, type, flags: [...kept, ...kind], rawType: n.type, rawFlags: n.flags };
    };
    const phrases = list => (list || []).map(x => ({ tick: x.tick, length: x.length, ms: x.msTime, msLength: x.msLength }));
    out.resolution = p.resolution;
    out.tempos = p.tempos; out.timeSignatures = p.timeSignatures;
    out.tracks = p.trackData.map(t => {
      const notes = t.noteEventGroups.flatMap(g => g.map(n => heard({ tick: n.tick, ms: n.msTime, type: types[n.type],
        length: n.length, msLength: n.msLength, flags: flags(n.flags) })));
      return {
        instrument: t.instrument, difficulty: t.difficulty, hash: sc.calculateTrackHash(p, t.instrument, t.difficulty).hash,
        notes, discoFlipped: notes.filter(n => n.rawType).length,
        starPower: phrases(t.starPowerSections), solos: phrases(t.soloSections),
      };
    });
  } catch (e) { out.parseError = String(e && e.message || e); }
}
console.log(JSON.stringify(out));
