export default function Limits() {
  return (
    <section className="limits" aria-labelledby="limits-heading">
      <h2 id="limits-heading" className="limits-heading">
        What this tool does not claim
      </h2>
      <dl>
        <div>
          <dt>This checklist is not an industry standard</dt>
          <dd>
            It is our judgement, built from the published reports and the interviews in the Round 1 plan. It
            is a data file, editable and readable in the repository.
          </dd>
        </div>
        <div>
          <dt>Missing does not mean the client does not need it</dt>
          <dd>
            Missing means this text did not mention it. The decision still has to be made by someone, and the
            default beside it is a proposal, not an agreement.
          </dd>
        </div>
        <div>
          <dt>Confirmed does not mean the client agreed</dt>
          <dd>
            Confirmed means these are the client's own words. Agreement is what the question lists are for.
          </dd>
        </div>
        <div>
          <dt>The tool has not priced the work</dt>
          <dd>
            It does not estimate cost, hours or days, and the brief carries no price. It stops at a draft; it
            cannot reach the client.
          </dd>
        </div>
      </dl>
    </section>
  )
}
