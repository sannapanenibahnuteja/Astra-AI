"""Pinned local ONNX embeddings; only explicit model setup uses the network."""
import threading
from desktop.local_models import model_root

MODEL_ID = 'nomic-v1.5-q8-679199c-mean-v1'
_lock = threading.Lock()
_session = None
_tokenizer = None
_warming = False


def load():
    global _session, _tokenizer
    with _lock:
        if _session is not None: return _session, _tokenizer
        import onnxruntime as ort
        from tokenizers import Tokenizer
        root = model_root('nomic-v1.5-q8')
        opts = ort.SessionOptions()
        opts.intra_op_num_threads = 2
        opts.inter_op_num_threads = 1
        tokenizer = Tokenizer.from_file(str(root/'tokenizer.json'))
        tokenizer.enable_truncation(max_length=512)
        session = ort.InferenceSession(str(root/'model_quantized.onnx'), sess_options=opts, providers=['CPUExecutionProvider'])
        _tokenizer, _session = tokenizer, session
        return session, tokenizer


def warm():
    global _warming
    if _session is not None or _warming: return
    try: model_root('nomic-v1.5-q8')
    except FileNotFoundError: return
    _warming=True
    def worker():
        global _warming
        try: load()
        except Exception: pass
        finally: _warming=False
    threading.Thread(target=worker,daemon=True,name='bob-local-memory-warm').start()


def ready(): return _session is not None


def embed(text):
    import numpy as np
    session, tokenizer = load()
    encoding = tokenizer.encode(str(text)[:3000])
    values = {'input_ids': encoding.ids, 'attention_mask': encoding.attention_mask, 'token_type_ids': encoding.type_ids}
    feeds = {i.name: np.asarray([values[i.name]], dtype=np.int64) for i in session.get_inputs()}
    outputs = session.run(None, feeds)
    hidden = next((np.asarray(x) for x in outputs if np.asarray(x).shape == (1,len(encoding.ids),768)), None)
    if hidden is None: raise ValueError('Unexpected local embedding output shape')
    mask=np.asarray(encoding.attention_mask,dtype=np.float32)
    vector=(hidden[0]*mask[:,None]).sum(axis=0)/max(float(mask.sum()),1.)
    norm=float(np.linalg.norm(vector))
    if not np.isfinite(vector).all() or not np.isfinite(norm) or norm<1e-9: raise ValueError('Invalid local embedding')
    return (vector/norm).tolist()
