# Prompt used to build this dashboard

Built with Claude (Anthropic) acting as an AI coding agent. The conversation had three prompts plus a follow-up.

## Prompt 1: scoping

> Country Dashboard: Brazil
>
> Can you help me with the following assignment? The country that I've chosen is Brazil.
>
> The indicators that I'm thinking about adding are: (1) Real Exchange Rate, (2) Real GDP growth,
> (3) Real GDP per capita growth, (4) Headline inflation, (5) Core inflation, (6) 10-year bond yield,
> (7) Central bank policy rate, (8) Government Debt as % of GDP
>
> Conceptually, I would like my dashboard to show: how under(over)valued the currency is, if the economy
> is improving/deteriorating, how the government is conducting the economy, and rates. Am I missing
> anything important?
>
> *(Attached: the assignment brief: choose 4–8 indicators from primary sources; report units, frequency,
> source and latest observation date per chart; specify exchange-rate quotation conventions and
> transformations; refresh on a schedule and show the last successful refresh separately from the latest
> observation; verify one observation per series and demonstrate a successful refresh.)*

## Prompt 2: build

> Charts:
> 1. Real exchange rate vs. its long-run average (let's keep it simple here for now. After I see the app we
>    can expand to more complex, better exchange rate analyses)
> 2. Real GDP growth, year over year (quarterly), with IBC-Br
> 3. Real GDP per capita in USD (I want to show whether the population is gaining/losing purchase power
>    outside its currency)
> 4. Unemployment rate
> 5. Headline IPCA and core, 12-month, with the target band
> 6. Selic, 10-year yield and real policy rate
> 7. Gross government debt, % of GDP
> 8. Primary balance, % of GDP
> 9. Current account, % of GDP

## Prompt 3: delivery format

> Please output it in a way I can upload the project on Github and open/run it in Streamlit
>
> *(Follow-up: keep it as simple as previous apps: just upload to GitHub and run in Streamlit.)*

## Later refinements (summarised)

- Layout: chart notes in an ⓘ button per chart; refresh status only in the sidebar; questions removed from
  the page; time-range selector top right; data checks in their own tab; latest value labelled at the end
  of every line (hidden with its line from the legend); Brazilian flag drawn next to the title.
- Chart 1: add the bilateral real exchange rate as the main line, normalised so the long-run average = 100,
  keep the real effective rate as a secondary line, start at the Plano Real (Jul 1994); format indexes as
  #,##0 and % changes as 0.0%.
- GDP per capita: no sources or notes in the legend (they live in the ⓘ).
- Time range: "All" renamed "Since beginning of Plano Real"; every chart starts in July 1994, each line
  from its first available observation.
- Time range opens on 10Y; a Custom option adds a year-range slider. Fixed: empty early BCB date windows
  no longer mark a series stale; monthly dates aligned so "12 months earlier" figures always resolve.
- Moved from Streamlit to GitHub only: a scheduled GitHub Action (twice a day) fetches the data, rebuilds a
  static page and publishes it on GitHub Pages. Each chart shows units under the title and source plus
  latest value · date under the chart; the question is back on the page; refresh status sits in a
  right-hand panel.
- Later: refresh status, cross-checks and run log merged into one "Data & refresh" tab; trimmed-mean core
  (IPCA-MS) and IBC-Br removed; GDP per capita in reais at constant prices added next to the US$ chart;
  official Tesouro Direto price feed used for the 10-year yield when the history file is unavailable.

## Design decisions the agent made (and why)

- **Primary sources only:** BCB (SGS, Focus), IBGE (SIDRA), Tesouro Nacional, BIS, World Bank. No
  aggregators.
- **Real exchange rate:** q = E × CPI(US) / IPCA, E = monthly average BRL per USD (PTAX), divided by its
  Jul 1994–latest average (= 100). Quoted like the market rate: above 100 = real weaker than average. The
  BIS real effective index is inverted to the same direction and rescaled the same way.
- **GDP per capita in US$:** rolling 12-month BCB GDP in US$ ÷ World Bank population (IBGE's annual
  population estimates have vintage breaks after the 2022 census), validated against the World Bank's
  own annual figure. It is nominal US$, as the chart notes.
- **10-year yield:** Brazil publishes no constant-maturity 10-year rate, so it is interpolated at exactly
  10 years between the two Tesouro Direto NTN-F bonds that bracket it.
- **Real policy rate:** ex-ante, (1 + Selic) / (1 + Focus median 12-month-ahead IPCA expectation) − 1.
- **Refresh:** a GitHub Actions workflow runs twice a day (and on demand), fetches every source, commits
  the data and log, and republishes the page. If a source fails, cached data are used and the chart is
  flagged stale.
