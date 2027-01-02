// What the type checker cannot tell from the player's scripts alone. The page does not use this file.

// An element of the page found by its id or a selector: a control, a dialog or a part of a drawing.
type Found = HTMLButtonElement & HTMLInputElement & HTMLDialogElement & {viewBox: SVGAnimatedRect};
interface Document {
  getElementById(id: string): Found | null;
  // What an event in the page comes from is one of its elements.
  addEventListener<K extends keyof DocumentEventMap>(type: K,
    listener: (event: DocumentEventMap[K] & {target: Found}) => void, options?: boolean | AddEventListenerOptions): void;
}
interface WindowEventMap {
  // The player says which move is being danced, or none.
  dancing: CustomEvent<number | null>;
}
interface ParentNode {
  querySelector(selectors: string): Found | null;
  querySelectorAll(selectors: string): NodeListOf<Found>;
}
interface Element {
  // The browser writes out whatever it is given.
  setAttribute(name: string, value: string | number | boolean): void;
  cloneNode(subtree?: boolean): this;
  closest(selectors: string): Found | null;
  // The app leaves the compiled dance on the player's frame.
  dance?: Dance;
}
interface CSSStyleDeclaration {
  setProperty(property: string, value: string | number): void;
}
interface HTMLElement {
  showPopover(options?: {source?: HTMLElement}): void;
}
interface Window {
  dancescore: Player;
  webkitAudioContext?: typeof AudioContext;
}
// A tune of the library: its `measure` in beats of its own, as the build read it from the file.
interface Shelved {
  title: string;
  file: string;
  measure: {bar: number, beats: number, lead: number, pace: number, halves: boolean};
}
// What the player offers the page that opened it.
interface Player {
  dance: Dance;
  readonly time: number;
  readonly move: number | undefined;
  readonly ticked: number;
  readonly tune: any;
  readonly sung: any;
  readonly first: any;
  readonly voices: number;
  seek(count: number): void;
  outdate(): void;
  // Whether a key was one of the player's.
  pressed(event: KeyboardEvent): boolean;
  offerKeys(keys: object[]): void;
  offerTunes(shelf: {tunes: Record<string, Shelved>, bytesOf(url: string): Promise<Uint8Array>} | null): void;
  offerSpec(read: () => Promise<{name: string, text: string}>): void;
}
// Filled in as the page is built.
declare const __PALETTE__: string[];
declare const __MESSAGES__: Record<string, string>;

// A dance as the compiler hands it over. A dancer is known by their place in `dancers`.
interface Dance {
  title: string;
  formation: string;
  units: string;
  lengthwise: boolean;
  tempo: number;
  tune?: string;
  'lead-in'?: number;
  // The tune itself, where the app has read it already.
  music?: {title: string, url?: string, data?: ArrayBuffer | Uint8Array, 'lead-in'?: number};
  source: Record<string, any>;
  appearance: Record<string, any>;
  'counts-per-bar': number;
  'cycle-counts': number;
  'duration-counts': number;
  'preroll-counts': number;
  'longways-groups': number[][][];
  dancers: {id: string, couple: number, role: string, partner: number}[];
  places: number[][];
  sections: {label: string, start: number, counts: number}[];
  events: Move[];
  cues: Cue[];
  frames: Frame[];
}
interface Move {
  figure: string;
  parameters: Record<string, any>;
  section: string;
  round: number;
  move: number;
  dancing: number[];
  start: number;
  counts: number;
  teaching: string;
  call: string;
  paths?: {dancer: number, leaders: number[], cut: number[]}[];
  onward?: {dancers: number[], until: number}[];
}
interface Cue {
  start: number;
  end: number;
  deadline: number;
  'action-start': number;
  text: string;
  figure?: string;
  round: number;
  // The player's own, for a move that is danced without a call.
  silent?: boolean;
}
interface Frame {
  count: number;
  // Across, down and the way each dancer faces.
  poses: number[][];
  // Two dancers, the hand each gives, and any who pass under.
  hands: any[][];
}
