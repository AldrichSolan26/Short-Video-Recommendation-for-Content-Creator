# Feature Specification: Daily Trending Short-Video Feed for Content Creators

**Feature**: `001-short-video-recommendation` (spec folder `specs/001-short-video-recommendation/`). Work happens on one git branch per Spec Kit step (for example `feature-speckit.plan`, `feature-speckit.tasks`), merged into `main` through pull requests.

**Created**: 2026-12-08

**Status**: Draft

**Input**: User description: "Creating Short-Video Recommendation works like tiktok"

**Clarified purpose** (2026-12-08): The product collects short videos and content trends that are currently popular, updated every day, so that content creators can browse them and use them to update their own content. Videos are not uploaded by users: the catalog is loaded by the system and refreshed daily. The first version is a small pilot with real creators, up to about 1,000 using it at the same time. Scale may be increased later depending on how the pilot performs.

## User Scenarios & Testing *(mandatory)*

### User Story 1 - Browse today's popular videos in my niche (Priority: P1)

A content creator opens the app and a currently popular short video starts playing full-screen in portrait orientation, the way it would in a familiar short-video app. They swipe up for the next video and down to go back. The feed is made of videos that are popular right now and is ordered for this creator: it leans toward their niche (for example food, fitness or comedy) and learns from what they watch, skip and save. Each video shows why it's notable, such as its view count and how fast it's growing, and links to the original post.

**Why this priority**: This is the core value: a creator can see in a few minutes what is working right now in their niche, in a format that feels like the platforms they publish on. Without it there is no product.

**Independent Test**: Load one day's collection of popular videos across several topics. A tester who picks "Food" as their niche should see mostly food videos, each with popularity figures and a link to the original, and the next videos should change as they skip or save.

**Acceptance Scenarios**:

1. **Given** a creator opens the app, **When** the feed loads, **Then** a popular video from the latest daily update starts playing automatically, full-screen, without extra taps.
2. **Given** a video is playing, **When** the creator swipes up, **Then** the next video plays at once; **When** they swipe down, **Then** the previous video plays again.
3. **Given** a video is playing, **When** the creator taps it, **Then** it pauses, and a second tap resumes it. When a video ends, it loops.
4. **Given** a video is playing, **When** the creator looks at the screen, **Then** they see the original creator's name, the caption, its topics and hashtags, its sound if known, its view, like and comment counts, how much it grew since the previous day, and the date it was published.
5. **Given** a creator chose "Food" as their niche, **When** they watch the first 20 videos, **Then** most of them are food videos.
6. **Given** a creator saves or watches to the end several videos of one style or topic and skips others, **When** the next videos load, **Then** more of them match what the creator engaged with.
7. **Given** a video is playing, **When** the creator chooses "Open original", **Then** the original post opens on the platform it came from.

---

### User Story 2 - See which trends are rising today (Priority: P2)

A creator opens a "Trends" screen that lists what is popular today as topics and hashtags, plus sounds where that information is available. Each trend shows how popular it is and whether it is new today, rising or falling compared with the previous days. The list can be shown for all niches or only for the creator's niche. Opening a trend shows its top videos and how its popularity changed over the last 7 days.

**Why this priority**: Individual videos show examples, but creators decide what to make based on trends: which hashtag, sound or format to use this week. This turns the feed into something a creator can act on. It depends on the daily data that Story 1 already uses.

**Independent Test**: After at least 2 daily updates, open "Trends" and check that each trend has a popularity measure and a correct "new", "rising" or "falling" label, that filtering by niche shows only that niche's trends, and that opening a trend shows its videos and a 7-day history.

**Acceptance Scenarios**:

1. **Given** the latest daily update has finished, **When** a creator opens "Trends", **Then** they see today's top trending topics and hashtags (and sounds, where available), ranked by popularity, with recent days counting more than earlier days.
2. **Given** a trend was more popular today than in the previous update, **When** it is listed, **Then** it is labelled "rising"; if less popular, "falling"; if it did not appear before, "new".
3. **Given** a creator chose a niche, **When** they filter "Trends" by their niche, **Then** only trends from that niche are shown.
4. **Given** a creator opens a trend, **When** the trend page loads, **Then** they see its top videos, which play in the same full-screen feed, and its popularity for each of the last 7 days, or for as many days as are available.

---

### User Story 3 - Save ideas for my next video (Priority: P3)

While browsing, a creator saves videos and trends they want to use to an "Ideas" list. They can add a short note to each saved item ("try this transition with my recipe"), see their saved items later, and remove them once used.

**Why this priority**: The goal is for creators to update their own content. Saving ideas turns browsing into a plan. Saves are also the strongest signal of what the creator finds useful, which improves their feed. The product delivers value without it, so it comes third.

**Independent Test**: Save 3 videos and 1 trend, add a note to one, close and reopen the app, and check that all 4 are still in "Ideas" with the note, and that removing one removes it.

**Acceptance Scenarios**:

1. **Given** a video or trend is shown, **When** the creator taps "Save", **Then** it is added to their "Ideas" list and the save is shown immediately.
2. **Given** an item is in "Ideas", **When** the creator adds or edits a note, **Then** the note is kept with that item.
3. **Given** a saved video is no longer in the latest daily update, **When** the creator opens "Ideas", **Then** the saved video is still listed with its details, its original link and the date it was saved.
4. **Given** an item is in "Ideas", **When** the creator removes it, **Then** it no longer appears in the list.

---

### User Story 4 - Pick my niche and steer the feed (Priority: P4)

A first-time creator is asked to pick one or more niches from a list of topics, and can change them later. While browsing, they can mark a video "Not interested" to see less like it. They can also reset what the app has learned about them so the feed starts fresh.

**Why this priority**: Niche choice makes the feed relevant from the first video. Story 1 can still be tested without it, using a fixed niche or none, so it comes after the core feed, trends and saving.

**Independent Test**: As a new creator, pick "Fitness" and check that at least half of the first 10 videos are fitness videos. Mark a video "Not interested" and check that its original creator does not appear in the next 20 videos. Reset and check that the feed starts fresh from the creator's chosen niches, as it did for a new creator, without asking for niches again.

**Acceptance Scenarios**:

1. **Given** a first-time creator, **When** they open the app, **Then** they are asked to pick niches, with a way to skip.
2. **Given** a creator picked niches, **When** the feed starts, **Then** at least half of the first 10 videos are from those niches.
3. **Given** a creator skipped niche selection, **When** the feed starts, **Then** the first 10 videos are today's most popular videos covering at least 4 different topics.
4. **Given** a video is playing, **When** the creator marks it "Not interested", **Then** the feed moves on and that video's original creator does not appear in the creator's next 20 videos.
5. **Given** a creator chooses to reset recommendations and confirms, **When** the feed reloads, **Then** their watch history and learned interests are cleared. Their saved "Ideas" and chosen niches are kept.

---

### User Story 5 - Know how fresh the data is (Priority: P5)

A creator can always see when the content was last updated. If today's update has not happened or failed, the app keeps working with the most recent data and makes clear how old it is.

**Why this priority**: Creators rely on the app because the content is current. Showing freshness keeps that trust. It is a small addition on top of the daily data used by every other story.

**Independent Test**: Check that the feed and "Trends" screens show the last update date. Simulate a failed update and check that the app still shows the previous day's videos and trends with a notice that they are from that day.

**Acceptance Scenarios**:

1. **Given** the latest daily update succeeded, **When** a creator looks at the feed or "Trends", **Then** they see the date and time of the last update.
2. **Given** today's update failed or has not run yet, **When** a creator opens the app, **Then** they see the most recent available videos and trends, with a notice saying which day they are from.

---

### Edge Cases

- **First day of data**: With only one daily update, there is nothing to compare against, so every trend is labelled "new" and trend history shows a single day.
- **Daily update fails or returns very few videos**: The app keeps showing the last successful day's content and says how old it is (Story 5). A partial update with fewer than half the usual number of videos is treated as failed.
- **Creator's niche has few popular videos today**: The feed shows all of them first, then fills with videos from related niches and the most popular videos overall, instead of running out.
- **Creator has seen every video in today's update**: The feed shows videos from the previous days' updates, then starts again with today's videos the creator watched longest ago, rather than ending or showing an error.
- **An original video is deleted or made private at its source**: It is removed from the feed and trends at the next daily update. It stays in a creator's "Ideas" with its saved details and a note that the original is no longer available.
- **Same video appears in several daily updates**: It is one video whose popularity figures are updated each day. It is not shown to the same creator again within 7 days unless they swipe back or open it from a trend or "Ideas".
- **Rapid swiping**: Only the visible video plays sound, and very fast skips count as weak "not interested" signals, not strong ones.
- **Slow or lost connection**: A loaded video keeps playing. If the next one can't load, the creator sees a clear message with a retry option instead of a frozen screen.

## Requirements *(mandatory)*

### Functional Requirements

**Daily collection of popular content**

- **FR-001**: System MUST collect short videos that are currently popular on YouTube Shorts once every day, at the same fixed time each day, so that each update is available by 00:00 UTC (see SC-001). The way sources are collected MUST allow more platforms to be added later without changing what creators see.
- **FR-002**: System MUST only collect content in ways the source platform permits, and MUST NOT present collected videos as the app's own: every video MUST credit its original creator and link to the original post.
- **FR-003**: For each collected video, System MUST record its source platform, original link, original creator, caption, topics, hashtags, sound (where the source provides it), length, publish date, view count, like count, comment count and the date of collection. A count the source hides or does not provide (for example, likes hidden or comments turned off by the original creator) MUST be recorded as unknown, not as 0.
- **FR-004**: System MUST collect only videos published within the last 30 days, so the catalog reflects what is popular now.
- **FR-005**: System MUST record each video's and each trend's popularity for every daily update and keep at least the last 30 days, so that day-to-day change and 7-day history can be shown.
- **FR-006**: System MUST treat a daily update that fails, or that returns fewer than half the usual number of videos, as failed, keep the last successful update in use, and record the failure.
- **FR-007**: System MUST remove videos that are no longer available at their source from the feed and trends at the next daily update.
- **FR-008**: System MUST show the date and time of the last successful update on the feed and "Trends" screens, in the creator's local time, and a notice when the content is not from today's update.

**Feed and playback**

- **FR-009**: System MUST show videos one at a time, full-screen, in portrait orientation, starting playback automatically.
- **FR-010**: Creators MUST be able to go to the next video by swiping up and the previous one by swiping down, pause and resume by tapping, and mute or unmute sound. Videos loop when they end.
- **FR-011**: System MUST prepare the next videos ahead of time so that moving to the next video feels instant (see SC-003).
- **FR-012**: System MUST show, over each video, the original creator's name, caption, topics, hashtags, sound if known, view, like and comment counts (marked as hidden when unknown), growth since the previous update and publish date, and offer "Open original".

**Recommendations**

- **FR-013**: System MUST build each creator's "For You" feed from videos in the latest daily update, ordered by a combination of how popular and fast-growing each video is and how well it matches the creator's niches and past behavior. Recent growth MUST count more than older growth, and a creator's recent behavior MUST count more than their older behavior, so the feed follows what is taking off now and how the creator's tastes change.
- **FR-014**: System MUST learn from these creator signals, from strongest to weakest: saves (strong positive); "Not interested" (strong negative); watching to the end or rewatching (positive); watching briefly (weak negative); skipping within 2 seconds (negative).
- **FR-015**: System MUST update the feed within the same session, so behavior in one batch of videos influences the next batch.
- **FR-016**: System MUST include roughly 1 in 10 videos from outside the creator's niches, so creators can spot trends crossing over from other niches.
- **FR-017**: System MUST NOT show more than 2 videos in a row from the same original creator, or more than 5 in a row from the same topic.
- **FR-018**: System MUST NOT show a creator a video they watched within the last 7 days, except when they swipe back, open it from a trend or "Ideas", or under the "seen every video" fallback in Edge Cases.
- **FR-019**: System MUST exclude an original creator from a creator's next 20 videos after the creator marks one of their videos "Not interested".
- **FR-020**: System MUST give creators who skipped niche selection a mix of today's most popular videos covering at least 4 topics in the first 10 videos.

**Trends**

- **FR-021**: System MUST provide a "Trends" screen listing today's top trending topics and hashtags, plus sounds where the source provides sound information, ranked by popularity with recent days counting more than earlier days, for all niches or filtered to one niche.
- **FR-022**: System MUST label each trend "new", "rising" or "falling" by comparing its popularity in the latest update with the previous update.
- **FR-023**: System MUST let creators open a trend to see its top videos in the full-screen feed and its popularity for each of the last 7 days, or as many days as are available.

**Ideas, niches and control**

- **FR-024**: Creators MUST be able to save videos and trends to an "Ideas" list, add and edit a note on each, and remove them.
- **FR-025**: Saved items MUST keep their details, original link and save date even after they leave the daily catalog or are removed at their source.
- **FR-026**: System MUST ask first-time creators to pick one or more niches from a list of topics, allow skipping, and let creators change their niches at any time.
- **FR-027**: Creators MUST be able to reset their watch history and learned interests after confirming, without losing their "Ideas" or niches.
- **FR-028**: Each creator MUST have a personal account so that their niches, history and "Ideas" are kept between visits and across devices.

**Accounts and privacy (pilot with real users)**

- **FR-029**: Creators MUST be able to sign up, sign in, sign out and reset a forgotten password.
- **FR-030**: Creators MUST accept the app's terms and privacy policy when signing up. The privacy policy MUST explain what the app records about them (niches, watch history, saves, notes) and why.
- **FR-031**: Creators MUST be able to delete their account. Deleting it MUST remove their personal data, including history, interest profile and "Ideas", within 30 days.
- **FR-032**: System MUST let an administrator see whether each daily update succeeded, how many videos and trends it collected, and how many creators are using the app.

### Key Entities *(include if feature involves data)*

- **Creator (user)**: A content creator using the app. Has chosen niches, a watch history, an "Ideas" list and an interest profile.
- **Popular video**: A short video collected from a source platform because it is popular. Has its source, original link, original creator, caption, topics, hashtags, sound, length, publish date and availability status.
- **Daily update**: One daily collection run, with its date, whether it succeeded, and how many videos and trends it collected.
- **Popularity snapshot**: A video's or trend's popularity figures (views, likes and comments) as recorded in one daily update. Comparing snapshots gives growth and "new / rising / falling".
- **Trend**: A topic, hashtag or sound that is popular across many videos in a daily update, with its niche and its popularity on each day.
- **Niche (topic)**: A content category, such as food or fitness, used for onboarding, filtering trends and ordering the feed.
- **Viewing event**: A record that a creator watched a video, how long they watched relative to the video's length, and when.
- **Saved idea**: A video or trend a creator saved, with their note and the save date.
- **Interest profile**: What the system has learned about a creator's tastes. It can be reset.

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: On at least 95% of days, a new daily update is available by 00:00 UTC.
- **SC-002**: Every video in a creator's "For You" feed comes from one of the last 2 successful daily updates, apart from the "seen every video" fallback.
- **SC-003**: For 95% of app opens, the first video starts playing within 2 seconds, and for 95% of swipes, the next video starts within 1 second.
- **SC-004**: For creators who chose a niche, at least 60% of their first 20 videos are from that niche.
- **SC-005**: In a usability test, at least 80% of pilot creators can name 3 trends relevant to their niche within 3 minutes of opening the app.
- **SC-006**: After one week of use, at least 70% of surveyed pilot creators say they found at least one idea they would use in their next video.
- **SC-007**: In 100% of spot checks, "new", "rising" and "falling" labels and growth figures match the change between the two most recent daily updates.
- **SC-008**: In 100% of cases, an original creator marked "Not interested" does not appear in that creator's next 20 videos.
- **SC-009**: The app meets SC-003 with up to 1,000 creators using it at the same time and 30 days of daily updates stored.
- **SC-010**: During the pilot, the app is available to creators at least 99% of the time each month.
- **SC-011**: At least 40% of creators who sign up in a given week return in each of the following 2 weeks.

## Assumptions

- "Works like TikTok" refers to the familiar interaction pattern: a full-screen vertical feed, swipe navigation and personalized ordering. The app is original, with its own name and look, and does not copy any existing app's branding or design.
- The first version is a pilot with real creators, up to about 1,000 using it at the same time. A large public launch is out of scope for now; scale targets will be revisited based on how the pilot performs.
- Pilot creators must meet the minimum age stated in the app's terms.
- Users of the app do not upload videos. All videos come from the daily collection of popular content.
- Each daily update collects roughly 500 to 2,000 popular videos.
- A "day" is one UTC day: "today's update" is the update available at the most recent 00:00 UTC, and "the previous update" is the one before it, 24 hours earlier. Dates and times are recorded in UTC and shown to creators in their own local time.
- The app keeps only the details listed in FR-003, not its own copies of the videos.
- The only source for this feature is YouTube Shorts, collected through YouTube's official access for developers and within its terms. TikTok, Instagram Reels and other platforms may be added as separate features once the pilot proves itself.
- "Popular" means ranked highly by YouTube's own popularity measures at the time of collection, adjusted by the app for growth since the previous day.
- YouTube gives little information about the sounds used in Shorts, so sound trends may be sparse or missing in this version. Topic and hashtag trends are the main trends.
- Videos are played through YouTube's own player or opened on YouTube, as YouTube's terms require.
- The main experience is on phones in portrait orientation. A desktop or web browser view, if offered, shows the same screens.
- Creators sign in with email and password or a common social sign-in. Watch history and interests are kept until the creator resets them or deletes their account.
- Creators see how much a video gets people interacting through its view, like and comment counts. Share counts are not shown, because YouTube does not provide them; they may be added for a future source platform that does.
- Reading or writing comments, messaging, following accounts inside the app, uploading or editing videos, in-app video creation tools, ads and analytics of the creator's own accounts are out of scope for this feature.
- Search across all videos is out of scope. Creators find content through the feed, the "Trends" screen and niche filters.
