export default function WelcomePage() {
  return (
    <main className="flex min-h-screen items-center justify-center bg-slate-50 px-6 py-12 text-slate-900">
      <section className="w-full max-w-2xl rounded-3xl bg-white p-10 text-center shadow-sm ring-1 ring-slate-200 sm:p-16">
        <p className="mb-4 text-sm font-semibold uppercase tracking-[0.18em] text-blue-700">
          Welcome
        </p>
        <h1 className="text-4xl font-bold tracking-tight sm:text-5xl">
          Interactive Bank Kiosk
        </h1>
        <p className="mx-auto mt-6 max-w-lg text-lg leading-8 text-slate-600">
          A simple, accessible starting point for your in-person banking experience.
        </p>
      </section>
    </main>
  )
}
