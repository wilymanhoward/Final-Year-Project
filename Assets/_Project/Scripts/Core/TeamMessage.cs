using System;
using System.Collections.Generic;
using System.Globalization;

namespace FYP.Detective
{
    /// <summary>Kinds of team-state messages. Req* go client → host; the others go host → clients.</summary>
    public enum TeamMessageKind
    {
        ReqStart, ReqEnd, ReqFound, ReqTag, ReqSubmit, ReqOwnership,
        Start, End, Found, Tag, Submit,
        /// <summary>Arm/disarm the next run (ReqArm client → host, Arm host → clients).</summary>
        ReqArm, Arm,
        /// <summary>Evidence board selection (Req* client → host, plain host → clients).</summary>
        ReqBoardSuspect, BoardSuspect, ReqBoardEvidence, BoardEvidence,
        /// <summary>A contamination entry of the sender's body (both directions).</summary>
        Contamination,
        /// <summary>The sender's briefing (detective) finished (both directions; Start waits for both).</summary>
        BriefingDone,
        /// <summary>Team briefing: the client tapped Begin (with its pose); the host starts both once both have.</summary>
        ReqBriefingReady,
        /// <summary>Team briefing: start now, with the shared detective spot (host -> client).</summary>
        BriefingGo,
    }

    /// <summary>
    /// One team-state message, as plain text "kind|field|field..." (sent as a Netcode named message). Ids may not
    /// contain '|' or ','; <see cref="TryParse"/> rejects anything malformed. Pure C#, unit tested.
    /// Fields per kind:
    ///   ReqStart                     startSource (StartNow | ParticipantStart)
    ///   ReqEnd / End                 reason
    ///   ReqFound / Found             clue, by
    ///   ReqTag / Tag                 clue, 1|0, by
    ///   ReqSubmit / Submit           by, suspect, evidence (comma-separated, may be empty)
    ///   ReqOwnership                 clue
    ///   Start                        caseCode, conditionCode, startSource, pairCode (the host's)
    ///   Contamination                zone, bodyPart, by
    ///   ReqArm                       1|0
    ///   Arm                          1|0, caseCode, pairCode (the host's: the client shows the right briefing and,
    ///                                with the same pair code, the same suspect-card order - SuspectOrder is seeded by it)
    ///   ReqBoardSuspect / BoardSuspect      suspect ("-" = none), by
    ///   ReqBoardEvidence / BoardEvidence    clue, 1|0, by
    ///   BriefingDone                 by
    ///   ReqBriefingReady             by, x, z, yaw          (CaseRoot-local floor pose of the sender)
    ///   BriefingGo                   x, z, yaw, ax, az, bx, bz (detective spot; A = host, B = client)
    /// </summary>
    public sealed class TeamMessage
    {
        public const string Name = "fyp.team";

        public TeamMessageKind Kind { get; private set; }
        public string ClueId { get; private set; }
        public string By { get; private set; }
        public bool Tagged { get; private set; }
        public SessionEndReason Reason { get; private set; }
        public string SuspectId { get; private set; }
        public IReadOnlyList<string> EvidenceIds { get; private set; } = Array.Empty<string>();
        public string CaseCode { get; private set; }
        public string ConditionCode { get; private set; }
        /// <summary>Start / Arm: the host's pair code.</summary>
        public string PairCode { get; private set; }
        public string ZoneId { get; private set; }
        public StartSource Source { get; private set; }
        public BodyPart Part { get; private set; }

        private static readonly char[] Forbidden = { '|', ',' };

        // ---- Builders ----

        public static string ReqStart(StartSource source) => Join(TeamMessageKind.ReqStart, source.ToString());
        public static string ReqEnd(SessionEndReason r) => Join(TeamMessageKind.ReqEnd, r.ToString());
        public static string End(SessionEndReason r) => Join(TeamMessageKind.End, r.ToString());
        public static string ReqFound(string clue, string by) => Join(TeamMessageKind.ReqFound, Id(clue), Id(by));
        public static string Found(string clue, string by) => Join(TeamMessageKind.Found, Id(clue), Id(by));
        public static string ReqTag(string clue, bool tagged, string by) => Join(TeamMessageKind.ReqTag, Id(clue), tagged ? "1" : "0", Id(by));
        public static string Tag(string clue, bool tagged, string by) => Join(TeamMessageKind.Tag, Id(clue), tagged ? "1" : "0", Id(by));
        public static string ReqSubmit(string by, string suspect, IEnumerable<string> evidence) => Join(TeamMessageKind.ReqSubmit, Id(by), Id(suspect), Ids(evidence));
        public static string Submit(string by, string suspect, IEnumerable<string> evidence) => Join(TeamMessageKind.Submit, Id(by), Id(suspect), Ids(evidence));
        public static string ReqOwnership(string clue) => Join(TeamMessageKind.ReqOwnership, Id(clue));
        public static string Start(string caseCode, string conditionCode, StartSource source, string pairCode) =>
            Join(TeamMessageKind.Start, Id(caseCode), Id(conditionCode), source.ToString(), Id(pairCode));
        public static string Contamination(string zone, BodyPart part, string by) => Join(TeamMessageKind.Contamination, Id(zone), part.ToString(), Id(by));
        /// <summary>Suspect id meaning "no suspect selected".</summary>
        public const string NoSuspect = "-";

        public static string ReqBoardSuspect(string suspect, string by) => Join(TeamMessageKind.ReqBoardSuspect, SuspectField(suspect), Id(by));
        public static string BoardSuspect(string suspect, string by) => Join(TeamMessageKind.BoardSuspect, SuspectField(suspect), Id(by));
        public static string ReqBoardEvidence(string clue, bool selected, string by) => Join(TeamMessageKind.ReqBoardEvidence, Id(clue), selected ? "1" : "0", Id(by));
        public static string BoardEvidence(string clue, bool selected, string by) => Join(TeamMessageKind.BoardEvidence, Id(clue), selected ? "1" : "0", Id(by));

        private static string SuspectField(string suspect) => string.IsNullOrEmpty(suspect) ? NoSuspect : Id(suspect);

        public static string BriefingDone(string by) => Join(TeamMessageKind.BriefingDone, Id(by));
        public static string ReqBriefingReady(string by, PlayerPose2D pose) =>
            Join(TeamMessageKind.ReqBriefingReady, Id(by), F(pose.X), F(pose.Z), F(pose.Yaw));
        public static string BriefingGo(BriefingSpot s) =>
            Join(TeamMessageKind.BriefingGo, F(s.X), F(s.Z), F(s.Yaw), F(s.AX), F(s.AZ), F(s.BX), F(s.BZ));

        /// <summary>ReqBriefingReady: the sender's pose. BriefingGo: the shared spot.</summary>
        public PlayerPose2D Pose { get; private set; }
        public BriefingSpot Spot { get; private set; }

        private static string F(float v) => v.ToString("0.###", CultureInfo.InvariantCulture);
        private static bool TryF(string s, out float v) =>
            float.TryParse(s, NumberStyles.Float, CultureInfo.InvariantCulture, out v) && !float.IsNaN(v) && !float.IsInfinity(v);
        public static string ReqArm(bool armed) => Join(TeamMessageKind.ReqArm, armed ? "1" : "0");
        public static string Arm(bool armed, string caseCode, string pairCode) =>
            Join(TeamMessageKind.Arm, armed ? "1" : "0", Id(caseCode), Id(pairCode));

        /// <summary>ReqArm / Arm: true = arm.</summary>
        public bool Armed { get; private set; }

        /// <summary>True if <paramref name="id"/> can be sent (non-empty, no '|' or ',').</summary>
        public static bool IsSendableId(string id) => !string.IsNullOrEmpty(id) && id.IndexOfAny(Forbidden) < 0;

        // ---- Parser ----

        public static bool TryParse(string text, out TeamMessage message)
        {
            message = null;
            if (string.IsNullOrEmpty(text)) return false;
            string[] f = text.Split('|');
            if (!Enum.TryParse(f[0], false, out TeamMessageKind kind) || !Enum.IsDefined(typeof(TeamMessageKind), kind)) return false;
            if (int.TryParse(f[0], NumberStyles.Integer, CultureInfo.InvariantCulture, out _)) return false;   // "3" isn't a name
            var m = new TeamMessage { Kind = kind };
            switch (kind)
            {
                case TeamMessageKind.ReqStart:
                    if (f.Length != 2 || !TrySource(f[1], out StartSource rs)) return false;
                    m.Source = rs;
                    break;
                case TeamMessageKind.ReqEnd:
                case TeamMessageKind.End:
                    if (f.Length != 2 || !TryReason(f[1], out SessionEndReason r)) return false;
                    m.Reason = r;
                    break;
                case TeamMessageKind.ReqFound:
                case TeamMessageKind.Found:
                    if (f.Length != 3 || !IsSendableId(f[1]) || !IsSendableId(f[2])) return false;
                    m.ClueId = f[1]; m.By = f[2];
                    break;
                case TeamMessageKind.ReqTag:
                case TeamMessageKind.Tag:
                    if (f.Length != 4 || !IsSendableId(f[1]) || (f[2] != "1" && f[2] != "0") || !IsSendableId(f[3])) return false;
                    m.ClueId = f[1]; m.Tagged = f[2] == "1"; m.By = f[3];
                    break;
                case TeamMessageKind.ReqSubmit:
                case TeamMessageKind.Submit:
                    if (f.Length != 4 || !IsSendableId(f[1]) || !IsSendableId(f[2])) return false;
                    m.By = f[1]; m.SuspectId = f[2];
                    m.EvidenceIds = f[3].Length == 0 ? Array.Empty<string>() : f[3].Split(',');
                    foreach (string e in m.EvidenceIds) if (e.Length == 0) return false;
                    break;
                case TeamMessageKind.ReqOwnership:
                    if (f.Length != 2 || !IsSendableId(f[1])) return false;
                    m.ClueId = f[1];
                    break;
                case TeamMessageKind.Start:
                    if (f.Length != 5 || !IsSendableId(f[1]) || !IsSendableId(f[2]) || !TrySource(f[3], out StartSource ss)
                        || !IsSendableId(f[4])) return false;
                    m.CaseCode = f[1]; m.ConditionCode = f[2]; m.Source = ss; m.PairCode = f[4];
                    break;
                case TeamMessageKind.ReqBoardSuspect:
                case TeamMessageKind.BoardSuspect:
                    if (f.Length != 3 || !IsSendableId(f[1]) || !IsSendableId(f[2])) return false;
                    m.SuspectId = f[1] == NoSuspect ? null : f[1]; m.By = f[2];
                    break;
                case TeamMessageKind.ReqBoardEvidence:
                case TeamMessageKind.BoardEvidence:
                    if (f.Length != 4 || !IsSendableId(f[1]) || (f[2] != "1" && f[2] != "0") || !IsSendableId(f[3])) return false;
                    m.ClueId = f[1]; m.Tagged = f[2] == "1"; m.By = f[3];
                    break;
                case TeamMessageKind.ReqArm:
                    if (f.Length != 2 || (f[1] != "1" && f[1] != "0")) return false;
                    m.Armed = f[1] == "1";
                    break;
                case TeamMessageKind.Arm:
                    if (f.Length != 4 || (f[1] != "1" && f[1] != "0") || !IsSendableId(f[2]) || !IsSendableId(f[3])) return false;
                    m.Armed = f[1] == "1";
                    m.CaseCode = f[2];
                    m.PairCode = f[3];
                    break;
                case TeamMessageKind.BriefingDone:
                    if (f.Length != 2 || !IsSendableId(f[1])) return false;
                    m.By = f[1];
                    break;
                case TeamMessageKind.ReqBriefingReady:
                    if (f.Length != 5 || !IsSendableId(f[1]) || !TryF(f[2], out float px) || !TryF(f[3], out float pz)
                        || !TryF(f[4], out float pyaw)) return false;
                    m.By = f[1];
                    m.Pose = new PlayerPose2D(px, pz, pyaw);
                    break;
                case TeamMessageKind.BriefingGo:
                {
                    if (f.Length != 8) return false;
                    var v = new float[7];
                    for (int i = 0; i < 7; i++) if (!TryF(f[i + 1], out v[i])) return false;
                    m.Spot = new BriefingSpot(v[0], v[1], v[2], v[3], v[4], v[5], v[6]);
                    break;
                }
                case TeamMessageKind.Contamination:
                    if (f.Length != 4 || !IsSendableId(f[1]) || !Enum.TryParse(f[2], false, out BodyPart part)
                        || !Enum.IsDefined(typeof(BodyPart), part) || !IsSendableId(f[3])) return false;
                    m.ZoneId = f[1]; m.Part = part; m.By = f[3];
                    break;
                default:
                    return false;
            }
            message = m;
            return true;
        }

        private static bool TrySource(string s, out StartSource source)
        {
            return Enum.TryParse(s, false, out source) && Enum.IsDefined(typeof(StartSource), source)
                && !int.TryParse(s, NumberStyles.Integer, CultureInfo.InvariantCulture, out _);
        }

        private static bool TryReason(string s, out SessionEndReason r)
        {
            return Enum.TryParse(s, false, out r) && Enum.IsDefined(typeof(SessionEndReason), r)
                && !int.TryParse(s, NumberStyles.Integer, CultureInfo.InvariantCulture, out _);
        }

        private static string Join(TeamMessageKind kind, params string[] fields)
        {
            return fields.Length == 0 ? kind.ToString() : kind + "|" + string.Join("|", fields);
        }

        private static string Id(string id)
        {
            if (!IsSendableId(id)) throw new ArgumentException("Id must be non-empty without '|' or ',': " + id);
            return id;
        }

        private static string Ids(IEnumerable<string> ids)
        {
            if (ids == null) return string.Empty;
            var list = new List<string>();
            foreach (string id in ids) list.Add(Id(id));
            return string.Join(",", list);
        }
    }
}
