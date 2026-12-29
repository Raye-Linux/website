import { DonatePage, donateMetadata } from "@/components/donate/donate-page";

export const metadata = donateMetadata("fr");
export default function Page() { return <DonatePage locale="fr" />; }
