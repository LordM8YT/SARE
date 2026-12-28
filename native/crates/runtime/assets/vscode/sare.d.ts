// SARE world script API, for autocomplete in VS Code (JavaScript).
// Written by SARE Studio; changes here are replaced.
// Full guide: docs/world-scripts.md in the SARE repository.

interface Vector {
  x: number; y: number; z: number;
  length(): number;
  distance(other: Vector): number;
}
interface Color {}
interface Connection { disconnect(): void }
interface Timer { stop(): void }
type AttributeValue = boolean | number | string | Vector | null | undefined;
type EventName = "enter" | "leave" | "use" | "checkpoint" | "finish" | "join" | "quit" | (string & {});

interface SareObject {
  readonly id: number;
  readonly name: string;
  /** Set to show or hide the object. */
  visible: boolean;
  /** Set to move it at once. */
  position: Vector;
  /** Degrees, 0 faces north. */
  heading: number;
  /** rgb(r, g, b), or null for its own colours. */
  color: Color | null;
  readonly tags: string[];
  readonly original: SareObject | null;
  readonly exists: boolean;
  show(): void;
  hide(): void;
  toggle(): void;
  moveTo(to: Vector, seconds: number, heading?: number): void;
  turnTo(heading: number, seconds: number): void;
  on(event: EventName, fn: (player: Player, object: SareObject, ...rest: any[]) => void): Connection;
  clone(at?: Vector, heading?: number): SareObject;
  destroy(): void;
  get(name: string): AttributeValue;
  set(name: string, value: AttributeValue): void;
  hasTag(tag: string): boolean;
  addTag(tag: string): void;
  removeTag(tag: string): void;
}

interface Player {
  readonly id: number;
  readonly name: string;
  /** null until the player has spawned. */
  readonly position: Vector | null;
  readonly driving: boolean;
  message(text: string, seconds?: number): void;
  teleport(to: SareObject | Vector, heading?: number): void;
  hud(name: string, text: string | null): void;
}

declare const script: { readonly name: string; readonly object: SareObject | null };

declare const world: {
  find(name: string): SareObject | null;
  objects(): SareObject[];
  players(): Player[];
  tagged(tag: string): SareObject[];
  message(text: string, seconds?: number): void;
  hud(name: string, text: string | null): void;
  hour(): number;
  setHour(hour: number): void;
  weather(): "clear" | "cloudy" | "rain" | "fog";
  setWeather(name: "clear" | "cloudy" | "rain" | "fog"): void;
  time(): number;
  on(event: "join" | "quit", fn: (player: Player) => void): Connection;
  on(event: "enter" | "leave" | "use", fn: (player: Player, object: SareObject) => void): Connection;
  on(event: "checkpoint", fn: (player: Player, race: string, number: number, total: number) => void): Connection;
  on(event: "finish", fn: (player: Player, race: string, seconds: number) => void): Connection;
  on(event: "enter" | "leave" | "use", target: SareObject | string, fn: (player: Player, object: SareObject) => void): Connection;
  on(event: EventName, fn: (...args: any[]) => void): Connection;
  on(event: EventName, target: SareObject | string, fn: (...args: any[]) => void): Connection;
  emit(name: string, ...values: any[]): void;
};

declare function vector(x: number, y: number, z: number): Vector;
declare function rgb(r: number, g: number, b: number): Color;
/** Pause this script: `await wait(2)`. */
declare function wait(seconds: number): Promise<void>;
declare function spawn(fn: () => void): void;
declare function delay(seconds: number, fn: () => void): void;
declare function every(seconds: number, fn: () => void): Timer;
declare function print(...values: any[]): void;
