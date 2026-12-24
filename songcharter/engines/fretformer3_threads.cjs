"use strict";
// Loaded into the new engine's process before the engine itself (node --require; engines/fretformer3.py): every model
// session that names no thread count of its own gets $SONGCHARTER_ENGINE_THREADS threads. The engine has no setting for
// it and would take one a core, so the same song would run with another count on another machine. The engine's own code
// is not changed. It stops the engine, with its reason on stderr, rather than let it run with another count.
const threads = Number(process.env.SONGCHARTER_ENGINE_THREADS);
if (!Number.isInteger(threads) || threads < 1) throw new Error("SONGCHARTER_ENGINE_THREADS is not a thread count");
// the engine's own copy: looked up from the engine's folder, which is the process's working folder
const ort = require(require.resolve("onnxruntime-node", { paths: [process.cwd()] }));
const create = ort.InferenceSession.create;
if (typeof create !== "function") throw new Error("onnxruntime-node has no InferenceSession.create");
ort.InferenceSession.create = function (source, options = {}, ...rest) {
  if (options === null || typeof options !== "object") throw new Error("a model session was opened without options");
  const own = options.intraOpNumThreads ? options : { ...options, intraOpNumThreads: threads };
  return create.call(this, source, own, ...rest);
};
