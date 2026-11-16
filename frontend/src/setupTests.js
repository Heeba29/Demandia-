// jsdom n'a pas ResizeObserver, nécessaire aux graphiques.
globalThis.ResizeObserver = class {
  observe() {}
  unobserve() {}
  disconnect() {}
};
