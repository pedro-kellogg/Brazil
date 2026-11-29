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

## Design decisions the agent made (and why)

- **Primary sources only:** BCB (SGS, Focus), IBGE (SIDRA), Tesouro Nacional, BIS, World Bank. No
  aggregators.
- **Real exchange rate:** BIS broad real effective index (64 trading partners) rather than bilateral
  USD/BRL, compared with its post-float average (2000–latest) ±1 standard deviation.
- **GDP per capita in US$:** rolling 12-month BCB GDP in US$ ÷ World Bank population (IBGE's annual
  population estimates have vintage breaks after the 2022 census), validated against the World Bank's
  own annual figure. It is nominal US$, as the chart notes.
- **10-year yield:** Brazil publishes no constant-maturity 10-year rate, so it is interpolated at exactly
  10 years between the two Tesouro Direto NTN-F bonds that bracket it.
- **Real policy rate:** ex-ante, (1 + Selic) / (1 + Focus median 12-month-ahead IPCA expectation) − 1.
- **Refresh:** the app itself re-fetches every source at most every 6 hours (Streamlit cache with a TTL),
  plus a manual "Fetch latest data now" button. No separate scheduler to set up. If a source fails, cached
  data are used and the chart is flagged stale.
