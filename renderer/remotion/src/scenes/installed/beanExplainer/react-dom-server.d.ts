// The two functions the cached bitmaps use from react-dom. react-dom is a
// dependency; its type package is not, and two declarations are lighter than one.
declare module "react-dom/server" {
  import type { ReactElement } from "react";
  export function renderToStaticMarkup(element: ReactElement): string;
}

declare module "react-dom" {
  export function flushSync<R>(fn: () => R): R;
}
