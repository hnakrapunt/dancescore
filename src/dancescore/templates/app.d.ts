// What the type checker cannot tell from the app's scripts alone. The page does not use this file.

// Where a line of the editor's list belongs: a section, or a move within it.
interface Place {
  s: number;
  k?: number;
}
interface HTMLElement {
  where?: Place;
  // Gives a list's field the focus without opening it.
  rest?(): void;
  // Takes a choice of a list, as a press on it does.
  choose?(choice: string): void;
  // Brings what an element says up to date.
  tell?(): void;
  addEventListener<K extends keyof HTMLElementEventMap>(type: K,
    listener: (event: HTMLElementEventMap[K] & {target: Found, relatedTarget?: Found}) => void, options?: boolean | AddEventListenerOptions): void;
}
interface HTMLDivElement {
  addEventListener<K extends keyof HTMLElementEventMap>(type: K,
    listener: (event: HTMLElementEventMap[K] & {target: Found, relatedTarget?: Found}) => void, options?: boolean | AddEventListenerOptions): void;
}
interface Window {
  showSaveFilePicker?(options?: object): Promise<any>;
  showOpenFilePicker?(options?: object): Promise<any[]>;
}
declare const showSaveFilePicker: Window['showSaveFilePicker'];
declare const showOpenFilePicker: Window['showOpenFilePicker'];

// A dance as it is written. A move is its name alone, or its name with what it changes.
type Step = string | Record<string, Record<string, any>>;
interface Written {
  title: string;
  formation?: string;
  couples?: number;
  repeats?: number;
  tempo?: number;
  tune?: string;
  'lead-in'?: number;
  'counts-per-bar'?: number;
  libraries?: string[];
  source?: Record<string, any>;
  sections: {label: string, counts?: any, sequence: Step[]}[];
  // One run of moves, for a dance without sections.
  sequence?: Step[];
}
// How a setting or a parameter is chosen.
interface Control {
  default?: any;
  choices?: any[];
  says?: string[];
  title?: string;
  least?: number;
  most?: number;
  step?: number;
  text?: boolean;
  formula?: any;
}
// What the dance's libraries allow.
interface Allowed {
  formations: Record<string, {description: string, units: string, couples: number | null, fewest: number}>;
  figures: Record<string, {
    description: string,
    formations: string[],
    icon: string,
    lengths: any[],
    fewest: number,
    parameters: Record<string, Control>,
  }>;
  fields: Record<string, Control>;
  source: Record<string, 'list' | 'text'>;
}
// What the compiler answers. Each request has some of these, or an `error`.
interface Answer {
  error?: string;
  // The reason alone, for where it is shown, and the round it is in.
  plain?: string;
  round?: number;
  missing?: string;
  // Where in the dance the trouble is.
  at?: (string | number)[];
  dance?: Dance;
  warnings?: string[];
  unfinished?: string;
  document?: Written;
  head?: string;
  allowed?: Allowed;
  text?: string;
  ways?: any[];
  refused?: Record<string, string>;
  warned?: Record<string, string>;
  noted?: Record<string, string>;
}
// What a tune comes to beside the dance: why it cannot be used, where the two differ, or its length.
interface Measured {
  marked?: number;
  lead?: number;
  refused?: string;
  warned?: string;
  clashes?: boolean;
  noted?: string;
}
interface Said {
  text?: string;
  at?: (string | number)[];
  wrong?: boolean;
  note?: boolean;
}
// The dance being edited.
interface Editing {
  document: Written;
  tunes: Record<string, any>;
  head: string;
  allowed: Allowed;
  files: Record<string, string>;
  name: string;
  copy: boolean;
  before: any;
  saved: string | null;
  // The move that is open, counted through the whole dance.
  at: number | null;
  dirty: boolean;
  past: string[];
  future: string[];
  written: string;
  // The last dance that could be danced, and how many moves of the list it is a preview of.
  good: Dance | null;
  shown?: number | null;
  danced?: number | null;
  round?: number;
  said: Said;
  settings: boolean;
  about?: boolean;
}
