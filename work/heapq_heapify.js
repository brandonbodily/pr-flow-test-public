"use strict";

// Port of heapq.heapify: transform list into a min-heap, in-place, in O(len(x)) time.
// Mirrors CPython's _siftup / _siftdown so the resulting element order matches exactly.

function siftdown(heap, startpos, pos) {
  const newitem = heap[pos];
  while (pos > startpos) {
    const parentpos = (pos - 1) >> 1;
    const parent = heap[parentpos];
    if (newitem < parent) {
      heap[pos] = parent;
      pos = parentpos;
      continue;
    }
    break;
  }
  heap[pos] = newitem;
}

function siftup(heap, pos) {
  const endpos = heap.length;
  const startpos = pos;
  const newitem = heap[pos];
  let childpos = 2 * pos + 1;
  while (childpos < endpos) {
    const rightpos = childpos + 1;
    if (rightpos < endpos && !(heap[childpos] < heap[rightpos])) {
      childpos = rightpos;
    }
    heap[pos] = heap[childpos];
    pos = childpos;
    childpos = 2 * pos + 1;
  }
  heap[pos] = newitem;
  siftdown(heap, startpos, pos);
}

module.exports = function heapify(x) {
  const n = x.length;
  for (let i = (n >> 1) - 1; i >= 0; i--) {
    siftup(x, i);
  }
  return x;
};
