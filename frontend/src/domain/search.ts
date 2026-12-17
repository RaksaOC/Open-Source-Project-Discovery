/* The search domain: ranking methods, results and the views the UI renders. No fetching here.

   Both data sources produce these shapes: the live API through the mappers in src/data/api/, the preview
   data directly (src/data/mock/). `Method` and the method order match backend/app/domain.py. Keep them in step. */

export type Method = "boolean" | "tfidf" | "bm25" | "semantic" | "hybrid";

/** Tab order. Hybrid first: the best of the five on every V1 check (see the V1 comparison). */
export const METHOD_ORDER: Method[] = ["hybrid", "bm25", "semantic", "tfidf", "boolean"];
export const DEFAULT_METHOD: Method = "hybrid";

export const isMethod = (m: string | null | undefined): m is Method => !!m && (METHOD_ORDER as string[]).includes(m);

/** `kind` is what the method compares (shown in the tab tooltip); `blurb` is how, in one line. */
export const METHOD_INFO: Record<Method, { label: string; kind: string; blurb: string }> = {
  hybrid: { label: "Hybrid", kind: "Words + meaning", blurb: "0.4 × BM25 + 0.6 × semantic: exact words plus meaning." },
  bm25: { label: "BM25", kind: "Words", blurb: "Like TF-IDF, but repeats saturate and long READMEs are normalised." },
  semantic: { label: "Semantic", kind: "Meaning", blurb: "Matches meaning: “stock tracker” finds “inventory management”." },
  tfidf: { label: "TF-IDF", kind: "Words", blurb: "Rare words count more; repeating a word keeps raising the score." },
  boolean: { label: "Boolean", kind: "Exact match", blurb: "Every word must appear (AND); if too few match, the most words (OR)." },
};

const TECH_LABEL: Record<string, string> = {
  nestjs: "NestJS", express: "Express", nodejs: "Node.js", "node.js": "Node.js", react: "React", nextjs: "Next.js", "next.js": "Next.js",
  vue: "Vue", angular: "Angular", django: "Django", flask: "Flask", fastapi: "FastAPI", laravel: "Laravel", "spring-boot": "Spring Boot",
  spring: "Spring", rails: "Rails", flutter: "Flutter", firebase: "Firebase", postgresql: "PostgreSQL", mysql: "MySQL", mongodb: "MongoDB",
  sqlite: "SQLite", redis: "Redis", prisma: "Prisma", typeorm: "TypeORM", graphql: "GraphQL", docker: "Docker", kubernetes: "Kubernetes",
  typescript: "TypeScript", javascript: "JavaScript", python: "Python", java: "Java", php: "PHP", go: "Go", socketio: "Socket.IO",
  "socket.io": "Socket.IO", tailwind: "Tailwind", electron: "Electron", bootstrap: "Bootstrap", supabase: "Supabase", "c#": "C#",
};

export const techLabel = (t: string) => TECH_LABEL[t] ?? t;
export const isTech = (t: string) => t in TECH_LABEL;

export type DataSource = "preview" | "live";

export interface Reason {
  label: string;
  text: string;
}

/** Where a repository sits in the README link graph. Ranks: 1 = best, null = no link to judge by. */
export interface LinkView {
  citedBy: number; // READMEs that link to it
  linksTo: number; // repositories its README links to
  pagerankRank: number | null;
  hubRank: number | null; // HITS: how good its list of links is
  citedByTop: string[];
}

export interface RelatedRepo {
  full_name: string;
  url?: string; // live data: opens on GitHub, as it may not be in the results
  description: string;
  stars: number;
  complexity: string;
}

export interface ResultView {
  full_name: string;
  url: string;
  description: string;
  snippet: string; // README sentence shown under the description
  technologies: string[];
  complexity: string; // "beginner" | "intermediate" | "advanced" | "not specified"
  topics: string[];
  stars: number;
  forks: number;
  /** 0–1 for the score ring: the method's score relative to the top result (raw scores differ per method). */
  score: number;
  rawScore?: number;
  reasons: Reason[];
  language?: string;
  updated?: string; // ISO date
  license?: string;
  readme?: string;
  /** Text score and rank under every method, when the source can tell us. */
  methodScores: Record<Method, number | null> | null;
  methodRanks: Record<Method, number | null> | null;
  links: LinkView | null; // null: no README link to or from it
  related: RelatedRepo[];
}

export interface ParsedQuery {
  functionality: string;
  technologies: string[];
  complexity: string | null;
}

export interface SearchView {
  source: DataSource;
  query: string;
  method: Method;
  popular: boolean; // stars, forks and PageRank mixed into the order
  parsed: ParsedQuery | null;
  results: ResultView[];
  excluded: string[];
  highlight: string[]; // word stems to highlight
  tookMs: number;
}

/** A method and whether the server can run it right now (semantic needs its model). */
export interface MethodStatus {
  id: Method;
  available: boolean;
  reason: string | null;
}

export interface Health {
  ok: boolean; // the API can search
  indexReady: boolean;
  methods: Method[];
  defaultMethod: Method | null;
  corpusSize: number;
  builtAt: string | null;
  errors: Record<string, string>; // what is missing, in words a developer can act on
}

/** A facet: each value with how many repositories have it. */
export type Facet = [value: string, count: number][];

export type BrowseSort = "stars" | "pagerank" | "hubs";

/** Browsing the corpus with no query: filters and an order. */
export interface BrowseQuery {
  sort: BrowseSort;
  techs: string[]; // must use every one
  langs: string[]; // main language is any of these
  minStars: number;
  offset: number;
  limit: number;
}

export interface BrowseView {
  source: DataSource;
  total: number; // repositories that pass the filters
  items: ResultView[]; // score 0, no reasons: there is no query to rank by
  facets: { techs: Facet; langs: Facet };
}
