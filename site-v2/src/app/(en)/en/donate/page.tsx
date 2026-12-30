import { DonatePage, donateMetadata } from "@/components/donate/donate-page";

export const metadata = donateMetadata("en");
export default function Page() { return <DonatePage locale="en" />; }
