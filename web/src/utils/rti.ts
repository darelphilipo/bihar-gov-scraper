import type { ProjectProperties } from '../types';

const REPO_URL = 'https://github.com/darelphilipo/bihar-gov-scraper';

export function buildRealityCheckIssueUrl(
  project: ProjectProperties,
  coords: [number, number],
  disputeType: string,
  description: string,
  evidence: string
): string {
  const title = `[Reality Check] ${project.district}: ${project.title.slice(0, 72)}`;
  const body = [
    `### Project / Document ID`,
    project.id,
    '',
    `### District & Block`,
    `${project.district} / ${project.block || 'N/A'}`,
    '',
    `### Issue Category`,
    disputeType,
    '',
    `### GPS Coordinates (Latitude, Longitude)`,
    `${coords[1].toFixed(5)}, ${coords[0].toFixed(5)}`,
    '',
    `### Ground Observation`,
    description || '(Add your field observation here)',
    '',
    `### Evidence / Photo Links`,
    evidence || '(Drag & drop timestamped photo here or paste link)',
    '',
    `---`,
    `Official Source: ${project.source_url}`,
  ].join('\n');

  const params = new URLSearchParams({
    template: 'reality-check.yml',
    labels: 'reality-check,ground-truth',
    title,
    body,
  });
  return `${REPO_URL}/issues/new?${params.toString()}`;
}

export function buildRtiIssueUrl(project: ProjectProperties, draftText: string): string {
  const title = `[RTI / Proposal] ${project.district} — ${project.department.slice(0, 48)}`;
  const params = new URLSearchParams({
    template: 'rti-proposal.yml',
    labels: 'rti-draft,civic-proposal',
    title,
    body: draftText,
  });
  return `${REPO_URL}/issues/new?${params.toString()}`;
}

export function generateRtiDraft(project: ProjectProperties, lang: 'en' | 'hi' = 'en'): string {
  const today = new Date().toISOString().slice(0, 10);
  if (lang === 'hi') {
    return [
      `प्रति,`,
      `लोक सूचना पदाधिकारी (PIO),`,
      `${project.department},`,
      `जिला: ${project.district}, बिहार।`,
      ``,
      `दिनांक: ${today}`,
      `विषय: सूचना का अधिकार अधिनियम, 2005 की धारा 6(1) के अंतर्गत आवेदन।`,
      ``,
      `महोदय/महोदया,`,
      `कृपया निम्नलिखित परियोजना / अभिलेख से संबंधित प्रमाणित सूचना उपलब्ध कराने की कृपा करें:`,
      `- अभिलेख / परियोजना: ${project.title}`,
      `- संदर्भ आईडी: ${project.id} (तिथि: ${project.published_date || String(project.year)})`,
      `- आधिकारिक स्रोत: ${project.source_url}`,
      ``,
      `वांछित सूचना:`,
      `1. स्वीकृत प्राक्कलित राशि, कार्य आदेश की तिथि एवं कार्य पूर्ण करने की अंतिम समय-सीमा की प्रति।`,
      `2. अब तक भुगतान की गई राशि एवं मापी पुस्तिका (Measurement Book) का सार।`,
      `3. स्थल निरीक्षण रिपोर्ट एवं किसी भी विलंब/निरस्तीकरण के कारण।`,
      ``,
      `भवदीय,`,
      `[आपका नाम]`,
      `[पता / ईमेल / मोबाइल]`,
    ].join('\n');
  }

  return [
    `To,`,
    `The Public Information Officer (PIO),`,
    `${project.department},`,
    `District: ${project.district}, Bihar`,
    ``,
    `Date: ${today}`,
    `Subject: Application under Section 6(1) of the Right to Information (RTI) Act, 2005`,
    ``,
    `Sir / Madam,`,
    `I kindly request certified information regarding the following public record / project:`,
    `- Record / Project: ${project.title}`,
    `- Reference ID: ${project.id} (Date: ${project.published_date || String(project.year)})`,
    `- Block / Location: ${project.block || project.district}`,
    `- Official Portal URL: ${project.source_url}`,
    project.contractor ? `- Listed Contractor: ${project.contractor}` : null,
    project.budget_crore ? `- Reported Allocation: Rs. ${project.budget_crore} Cr` : null,
    ``,
    `Specific Information Requested:`,
    `1. Certified copy of the administrative approval, sanctioned estimate, and work order with deadline.`,
    `2. Itemized expenditure released till date and current physical completion status.`,
    `3. Copy of the latest site inspection report and reasons for any delay, revision, or cancellation.`,
    `4. Name and designation of the supervising engineer / nodal officer responsible for verification.`,
    ``,
    `I am willing to pay the prescribed statutory fee under the RTI Act, 2005.`,
    ``,
    `Yours faithfully,`,
    `[Your Name]`,
    `[Full Postal Address / Email / Phone]`,
  ]
    .filter((line): line is string => line !== null)
    .join('\n');
}
