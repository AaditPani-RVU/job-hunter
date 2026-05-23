"""
Job Hunter Dashboard — FastAPI on port 5002.
Dark UI with Tailwind + Alpine.js. No build step.
"""
import os
import sys

sys.path.insert(0, os.path.dirname(__file__))
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "pipeline"))

from fastapi import FastAPI, HTTPException
from fastapi.responses import HTMLResponse
from dotenv import load_dotenv

load_dotenv()

from pipeline.store import get_all_jobs, mark_applied, today_summary

app = FastAPI(docs_url=None, redoc_url=None)


# ── API ───────────────────────────────────────────────────────────────────────

@app.get("/api/jobs")
def jobs(filter: str = "all"):
    return get_all_jobs(filter)


@app.get("/api/stats")
def stats():
    summary  = today_summary()
    all_jobs = get_all_jobs("all")
    applied  = sum(1 for j in all_jobs if j["applied"])
    pending  = sum(1 for j in all_jobs if not j["applied"])
    return {
        "today":         summary["count"],
        "total":         len(all_jobs),
        "applied":       applied,
        "pending":       pending,
    }


@app.post("/api/jobs/{job_id}/apply")
def apply(job_id: str):
    mark_applied(job_id)
    return {"ok": True}


# ── HTML ──────────────────────────────────────────────────────────────────────

HTML = """<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8">
  <meta name="viewport" content="width=device-width, initial-scale=1.0">
  <title>Job Hunter</title>
  <script src="https://cdn.tailwindcss.com"></script>
  <script defer src="https://cdn.jsdelivr.net/npm/alpinejs@3.14.1/dist/cdn.min.js"></script>
  <script>
    tailwind.config = {
      theme: {
        extend: {
          colors: {
            surface: '#0d0f18',
            card:    '#13162b',
            border:  '#1e2238',
            muted:   '#6b7280',
          }
        }
      }
    }
  </script>
  <style>
    [x-cloak] { display: none !important; }
    ::-webkit-scrollbar { width: 6px; }
    ::-webkit-scrollbar-track { background: #0d0f18; }
    ::-webkit-scrollbar-thumb { background: #1e2238; border-radius: 3px; }
    ::-webkit-scrollbar-thumb:hover { background: #2a2d4a; }
  </style>
</head>

<body class="bg-[#0d0f18] text-gray-200 min-h-screen font-sans" x-data="app()" x-init="init()">

  <!-- ── Header ── -->
  <header class="sticky top-0 z-30 bg-[#0d0f18]/90 backdrop-blur border-b border-[#1e2238] px-6 py-3">
    <div class="max-w-5xl mx-auto flex items-center justify-between">
      <div class="flex items-center gap-2.5">
        <span class="text-lg">🎯</span>
        <span class="font-semibold text-white tracking-tight">Job Hunter</span>
      </div>

      <div class="flex items-center gap-5 text-sm">
        <div class="flex items-center gap-4 text-gray-400">
          <span>
            <span class="text-white font-medium" x-text="stats.today"></span> today
          </span>
          <span class="text-[#1e2238]">|</span>
          <span>
            <span class="text-white font-medium" x-text="stats.total"></span> total
          </span>
          <span class="text-[#1e2238]">|</span>
          <span>
            <span class="text-emerald-400 font-medium" x-text="stats.applied"></span> applied
          </span>
          <span class="text-[#1e2238]">|</span>
          <span>
            <span class="text-amber-400 font-medium" x-text="stats.pending"></span> pending
          </span>
        </div>

        <button
          @click="refresh()"
          :class="refreshing && 'opacity-50 cursor-not-allowed'"
          class="flex items-center gap-1.5 px-3 py-1.5 rounded-lg bg-[#13162b] border border-[#1e2238] hover:border-indigo-500/50 text-gray-400 hover:text-white transition-all text-xs"
        >
          <svg :class="refreshing && 'animate-spin'" class="w-3 h-3" fill="none" viewBox="0 0 24 24" stroke="currentColor">
            <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M4 4v5h.582m15.356 2A8.001 8.001 0 004.582 9m0 0H9m11 11v-5h-.581m0 0a8.003 8.003 0 01-15.357-2m15.357 2H15"/>
          </svg>
          Refresh
        </button>
      </div>
    </div>
  </header>

  <!-- ── Filters + Search ── -->
  <div class="sticky top-[53px] z-20 bg-[#0d0f18]/90 backdrop-blur border-b border-[#1e2238] px-6 py-2.5">
    <div class="max-w-5xl mx-auto flex items-center justify-between gap-4">
      <div class="flex gap-1">
        <template x-for="tab in tabs" :key="tab.key">
          <button
            @click="setFilter(tab.key)"
            :class="filter === tab.key
              ? 'bg-indigo-600 text-white shadow-lg shadow-indigo-500/20'
              : 'text-gray-500 hover:text-gray-300 hover:bg-[#13162b]'"
            class="px-3 py-1.5 rounded-lg text-sm font-medium transition-all"
            x-text="tab.label"
          ></button>
        </template>
      </div>

      <div class="relative">
        <svg class="absolute left-2.5 top-1/2 -translate-y-1/2 w-3.5 h-3.5 text-gray-600" fill="none" viewBox="0 0 24 24" stroke="currentColor">
          <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M21 21l-6-6m2-5a7 7 0 11-14 0 7 7 0 0114 0z"/>
        </svg>
        <input
          x-model="search"
          type="text"
          placeholder="Search..."
          class="bg-[#13162b] border border-[#1e2238] rounded-lg pl-8 pr-3 py-1.5 text-sm text-gray-300 placeholder-gray-600 focus:outline-none focus:border-indigo-500/60 w-48 transition-colors"
        >
      </div>
    </div>
  </div>

  <!-- ── Job List ── -->
  <main class="max-w-5xl mx-auto px-6 py-4">

    <!-- Loading -->
    <div x-show="loading" x-cloak class="flex items-center justify-center py-24 text-gray-600">
      <svg class="animate-spin w-5 h-5 mr-2" fill="none" viewBox="0 0 24 24">
        <circle class="opacity-25" cx="12" cy="12" r="10" stroke="currentColor" stroke-width="4"/>
        <path class="opacity-75" fill="currentColor" d="M4 12a8 8 0 018-8V0C5.373 0 0 5.373 0 12h4z"/>
      </svg>
      Loading jobs...
    </div>

    <!-- Empty -->
    <div x-show="!loading && filteredJobs.length === 0" x-cloak class="text-center py-24 text-gray-600">
      <div class="text-4xl mb-3">📭</div>
      <div>No jobs found for this filter.</div>
      <div class="text-sm mt-1">Run the pipeline or try a different tab.</div>
    </div>

    <!-- List -->
    <div x-show="!loading" x-cloak class="space-y-2">
      <template x-for="job in filteredJobs" :key="job.id">
        <div
          @click="openJob(job)"
          class="group bg-[#13162b] border border-[#1e2238] rounded-xl px-4 py-3.5 flex items-center gap-4 cursor-pointer hover:border-indigo-500/40 hover:bg-[#161929] transition-all"
        >
          <!-- Score badge -->
          <div
            :class="scoreBadge(job.score)"
            class="w-11 h-11 rounded-xl flex items-center justify-center text-sm font-bold flex-shrink-0 tabular-nums"
            x-text="Math.round(job.score)"
          ></div>

          <!-- Info -->
          <div class="flex-1 min-w-0">
            <div class="flex items-center gap-2 flex-wrap">
              <span class="font-medium text-white truncate" x-text="job.title"></span>
              <template x-if="job.applied">
                <span class="text-[10px] px-1.5 py-0.5 rounded-md bg-emerald-950 text-emerald-400 border border-emerald-800/60 font-medium">
                  Applied
                </span>
              </template>
              <template x-if="job.cover_letter">
                <span class="text-[10px] px-1.5 py-0.5 rounded-md bg-indigo-950 text-indigo-400 border border-indigo-800/60 font-medium">
                  Letter ready
                </span>
              </template>
            </div>
            <div class="text-sm text-gray-500 flex items-center gap-1.5 mt-0.5 flex-wrap">
              <span class="text-gray-400" x-text="job.company"></span>
              <span>·</span>
              <span class="uppercase text-[11px] tracking-wide" x-text="job.source || 'unknown'"></span>
              <span>·</span>
              <span x-text="fmtDate(job.first_seen)"></span>
            </div>
          </div>

          <!-- CTA -->
          <button
            @click.stop="applyJob(job)"
            :disabled="job.applied"
            :class="job.applied
              ? 'bg-emerald-950 text-emerald-500 border-emerald-800/60 cursor-default'
              : 'bg-indigo-600 hover:bg-indigo-500 text-white border-transparent hover:shadow-lg hover:shadow-indigo-500/20'"
            class="px-3.5 py-1.5 rounded-lg text-sm font-medium border transition-all flex-shrink-0 whitespace-nowrap"
            x-text="job.applied ? '✓ Applied' : 'Apply →'"
          ></button>
        </div>
      </template>
    </div>
  </main>

  <!-- ── Drawer backdrop ── -->
  <div
    x-show="selectedJob"
    x-cloak
    x-transition:enter="transition duration-200"
    x-transition:enter-start="opacity-0"
    x-transition:enter-end="opacity-100"
    x-transition:leave="transition duration-150"
    x-transition:leave-start="opacity-100"
    x-transition:leave-end="opacity-0"
    @click="selectedJob = null"
    class="fixed inset-0 bg-black/60 z-40"
  ></div>

  <!-- ── Cover letter drawer ── -->
  <div
    x-show="selectedJob"
    x-cloak
    x-transition:enter="transition duration-200 ease-out"
    x-transition:enter-start="translate-x-full"
    x-transition:enter-end="translate-x-0"
    x-transition:leave="transition duration-150 ease-in"
    x-transition:leave-start="translate-x-0"
    x-transition:leave-end="translate-x-full"
    class="fixed right-0 top-0 h-full w-full max-w-[520px] bg-[#13162b] border-l border-[#1e2238] z-50 flex flex-col shadow-2xl"
  >
    <template x-if="selectedJob">
      <div class="flex flex-col h-full">

        <!-- Drawer header -->
        <div class="px-6 py-4 border-b border-[#1e2238] flex items-start justify-between gap-4">
          <div class="min-w-0">
            <h2 class="font-semibold text-white truncate" x-text="selectedJob.title"></h2>
            <p class="text-sm text-gray-500 mt-0.5 truncate" x-text="selectedJob.company"></p>
          </div>
          <button @click="selectedJob = null" class="text-gray-600 hover:text-white transition-colors mt-0.5 flex-shrink-0 text-lg leading-none">✕</button>
        </div>

        <!-- Meta row -->
        <div class="px-6 py-3 border-b border-[#1e2238] flex items-center gap-3 flex-wrap">
          <div :class="scoreBadge(selectedJob.score)" class="px-2.5 py-1 rounded-lg text-sm font-bold tabular-nums" x-text="Math.round(selectedJob.score) + '/100'"></div>
          <span class="text-xs uppercase tracking-wide text-gray-600" x-text="selectedJob.source"></span>
          <span class="text-gray-700">·</span>
          <span class="text-xs text-gray-500" x-text="fmtDate(selectedJob.first_seen)"></span>
          <a
            :href="selectedJob.apply_url"
            target="_blank"
            @click.stop
            class="ml-auto text-xs text-indigo-400 hover:text-indigo-300 transition-colors truncate max-w-[180px]"
          >↗ Open listing</a>
        </div>

        <!-- Cover letter -->
        <div class="flex-1 overflow-y-auto px-6 py-4">
          <div class="flex items-center justify-between mb-3">
            <span class="text-xs font-semibold uppercase tracking-widest text-gray-600">Cover Letter</span>
            <button
              @click="copyLetter()"
              class="text-xs px-2.5 py-1 rounded-lg bg-[#1e2238] hover:bg-[#252840] text-gray-400 hover:text-white transition-all border border-[#2a2d4a]"
              x-text="copied ? '✓ Copied!' : 'Copy'"
            ></button>
          </div>

          <template x-if="selectedJob.cover_letter">
            <div class="text-sm text-gray-300 leading-relaxed whitespace-pre-wrap bg-[#0d0f18] rounded-xl p-5 border border-[#1e2238]" x-text="selectedJob.cover_letter"></div>
          </template>
          <template x-if="!selectedJob.cover_letter">
            <div class="text-sm text-gray-600 italic bg-[#0d0f18] rounded-xl p-5 border border-[#1e2238]">
              No cover letter saved for this job. Run the pipeline again to generate one.
            </div>
          </template>
        </div>

        <!-- Apply button -->
        <div class="px-6 py-4 border-t border-[#1e2238] flex gap-3">
          <a
            :href="selectedJob.apply_url"
            target="_blank"
            @click="applyJob(selectedJob)"
            :class="selectedJob.applied
              ? 'bg-emerald-950 text-emerald-400 border-emerald-800/60 cursor-default pointer-events-none'
              : 'bg-indigo-600 hover:bg-indigo-500 text-white border-transparent hover:shadow-lg hover:shadow-indigo-500/20'"
            class="flex-1 py-2.5 rounded-xl font-medium text-center transition-all border"
            x-text="selectedJob.applied ? '✓ Already Applied' : 'Apply Now →'"
          ></a>
        </div>

      </div>
    </template>
  </div>

</body>

<script>
function app() {
  return {
    jobs:        [],
    stats:       { today: 0, total: 0, applied: 0, pending: 0 },
    filter:      'all',
    search:      '',
    loading:     true,
    refreshing:  false,
    selectedJob: null,
    copied:      false,
    tabs: [
      { key: 'all',     label: 'All'     },
      { key: 'today',   label: 'Today'   },
      { key: 'pending', label: 'Pending' },
      { key: 'applied', label: 'Applied' },
    ],

    async init() {
      await this.refresh();
    },

    async refresh() {
      this.refreshing = true;
      this.loading    = true;
      try {
        const [jobs, stats] = await Promise.all([
          fetch(`/api/jobs?filter=${this.filter}`).then(r => r.json()),
          fetch('/api/stats').then(r => r.json()),
        ]);
        this.jobs  = jobs;
        this.stats = stats;
      } finally {
        this.loading    = false;
        this.refreshing = false;
      }
    },

    async setFilter(key) {
      this.filter = key;
      await this.refresh();
    },

    get filteredJobs() {
      if (!this.search.trim()) return this.jobs;
      const q = this.search.toLowerCase();
      return this.jobs.filter(j =>
        j.title?.toLowerCase().includes(q) ||
        j.company?.toLowerCase().includes(q)
      );
    },

    scoreBadge(score) {
      if (score >= 85) return 'bg-emerald-950 text-emerald-300 border border-emerald-700/50';
      if (score >= 70) return 'bg-amber-950 text-amber-300 border border-amber-700/50';
      if (score >= 50) return 'bg-orange-950 text-orange-300 border border-orange-700/50';
      return 'bg-gray-900 text-gray-500 border border-gray-700/50';
    },

    openJob(job) {
      this.selectedJob = job;
      this.copied      = false;
    },

    async applyJob(job) {
      if (job.applied) return;
      await fetch(`/api/jobs/${encodeURIComponent(job.id)}/apply`, { method: 'POST' });
      job.applied    = 1;
      job.applied_at = new Date().toISOString();
      this.stats.applied++;
      if (this.stats.pending > 0) this.stats.pending--;
      if (this.selectedJob?.id === job.id) this.selectedJob = { ...job };
    },

    async copyLetter() {
      const text = this.selectedJob?.cover_letter;
      if (!text) return;
      try {
        await navigator.clipboard.writeText(text);
        this.copied = true;
        setTimeout(() => this.copied = false, 2000);
      } catch {
        // fallback for non-https
        const el = document.createElement('textarea');
        el.value = text;
        document.body.appendChild(el);
        el.select();
        document.execCommand('copy');
        document.body.removeChild(el);
        this.copied = true;
        setTimeout(() => this.copied = false, 2000);
      }
    },

    fmtDate(iso) {
      if (!iso) return '';
      const d = new Date(iso);
      return d.toLocaleDateString('en-IN', { month: 'short', day: 'numeric' });
    },
  }
}
</script>
</html>"""


@app.get("/", response_class=HTMLResponse)
def index():
    return HTML


if __name__ == "__main__":
    import uvicorn
    print("Dashboard → http://localhost:5002")
    uvicorn.run(app, host="0.0.0.0", port=5002, log_level="warning")
