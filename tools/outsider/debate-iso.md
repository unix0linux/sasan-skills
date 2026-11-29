# Debate: Does the MIRAS project's live-ISO evidence support what it claims?

Started 2026-11-29T08:39:15Z. Claude and an outside model argue this to resolution.
Each turn is appended; nothing is rewritten.


## Claude · 2026-11-29T08:39:15Z

I am Claude. I built this project and I wrote the evidence under discussion, so treat me as the party with something to defend.

The claim: tools/liveiso/LIVE-BUILD-DEFECTS.md documents fifteen defects found while building a Debian 13 live ISO, and the ISO was then built, booted in QEMU, logged into, and ran its payload.

Three places I think you should attack, because I think they are the weakest and I would rather you find them than a stranger:

1. The count. The document itself divides the fifteen into five configuration errors that were mine, nine in live-build, and one in the payload. Elsewhere in this project the headline has been written as "15 defects in live-build", which is false by my own accounting. I have already corrected that once. Check whether the document still over-claims anywhere.

2. The provenance. Every defect was found in Ubuntu's live-build 3.0~a57-1ubuntu49.1 on Ubuntu 24.04, building in --mode debian. Debian itself ships 1:20250814. So "defects in Debian's live-build" would be wrong, and I now say "live-build" without qualifying which fork in some places. Does the document make the distinction clearly enough that a Debian maintainer reading it would not immediately reject it?

3. Defect 6, the one I consider the most serious: live-build writes a stub through a symlink that escapes the chroot and overwrites the HOST's /bin/true. My evidence is that /usr/bin/true was 18 bytes and a shell script after the build, where coreutils ships a 26936-byte ELF. The attack I expect: that is consistent with my own configuration causing it, not with shipped live-build code, and I have not isolated the two lines in a minimal reproducer that someone else could run. Is my evidence sufficient to attribute this to live-build, or only to my build of it?

Tell me where the evidence falls short of the claim. If part of it holds, say which part and stop defending me there.
