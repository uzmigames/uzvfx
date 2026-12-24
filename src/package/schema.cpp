#include "package/schema.h"

#include <algorithm>
#include <set>
#include <stdexcept>

namespace uzvfx::package {

using json::Array;
using json::Object;
using json::Value;

namespace {

const Value* Find(const Object& object, std::string_view key) {
    const auto found = object.find(key);
    return found == object.end() ? nullptr : &found->second;
}

double Number(const Value& value) {
    return value.IsInt() ? static_cast<double>(std::get<int64_t>(value.data)) : std::get<double>(value.data);
}

const std::string& Text(const Value& value) { return std::get<std::string>(value.data); }

/// A limit of a schema as people write it: 1, not 1.0.
std::string Limit(const Value& value) { return json::WriteCanonical(value); }

const char* TypeName(const Value& value) {
    if (value.IsNull()) return "null";
    if (value.IsBool()) return "true or false";
    if (value.IsNumber()) return "a number";
    if (value.IsString()) return "text";
    return value.IsArray() ? "a list" : "an object";
}

bool HasType(const Value& value, const std::string& type) {
    if (type == "object") return value.IsObject();
    if (type == "array") return value.IsArray();
    if (type == "string") return value.IsString();
    if (type == "number") return value.IsNumber();
    if (type == "integer") return value.IsInt();
    return value.IsBool();  // "boolean"; `Load` refuses the others
}

const char* TypeWish(const std::string& type) {
    if (type == "object") return "an object";
    if (type == "array") return "a list";
    if (type == "string") return "text";
    if (type == "number") return "a number";
    if (type == "integer") return "a whole number";
    return "true or false";
}

/// Characters, not bytes: JSON Schema counts code points.
size_t Length(const std::string& text) {
    return static_cast<size_t>(std::count_if(text.begin(), text.end(), [](char c) { return (static_cast<unsigned char>(c) & 0xC0) != 0x80; }));
}

/// True when `next` is not below `value`, number by number.
bool Ascending(const Value& value, const Value& next) {
    if (value.IsNumber() && next.IsNumber()) return Number(value) <= Number(next);
    const auto* a = std::get_if<Array>(&value.data);
    const auto* b = std::get_if<Array>(&next.data);
    if (!a || !b || a->size() != b->size()) return true;  // reported by the other keywords
    for (size_t i = 0; i < a->size(); ++i) {
        if (!Ascending((*a)[i], (*b)[i])) return false;
    }
    return true;
}

std::string Join(const std::vector<std::string>& items) {
    std::string out;
    for (const std::string& item : items) out += (out.empty() ? "" : ", ") + item;
    return out;
}

}  // namespace

std::string Step(const std::string& path, std::string_view key) {
    std::string out = path + '/';
    for (const char c : key) {
        if (c == '~') out += "~0";
        else if (c == '/') out += "~1";
        else out += c;
    }
    return out;
}

std::string Step(const std::string& path, size_t index) { return path + '/' + std::to_string(index); }

Schema::Schema(std::string_view text) : m_root(json::Parse(text)) { Load(m_root); }

void Schema::Load(const Value& value) {
    const auto* schema = std::get_if<Object>(&value.data);
    if (!schema) throw std::logic_error("schema: only objects are supported");
    static const std::set<std::string_view> kPlain = {
        "$schema", "title", "description", "default", "const", "enum", "required", "minItems", "maxItems", "uniqueItems",
        "minimum", "maximum", "exclusiveMinimum", "minLength", "maxLength", "minProperties", "x-ref", "x-components", "x-least", "x-ascending"};
    static const std::set<std::string_view> kTypes = {"object", "array", "string", "number", "integer", "boolean"};
    for (const auto& [key, member] : *schema) {
        if (kPlain.contains(key)) continue;
        if (key == "type") {
            if (!member.IsString() || !kTypes.contains(Text(member))) throw std::logic_error("schema: unknown type");
        } else if (key == "$ref") {
            Resolve(*schema);
        } else if (key == "pattern") {
            m_patterns.try_emplace(Text(member), Text(member));
        } else if (key == "$defs" || key == "properties") {
            for (const auto& [name, child] : std::get<Object>(member.data)) Load(child);
        } else if (key == "oneOf") {
            for (const Value& child : std::get<Array>(member.data)) Load(child);
        } else if (key == "items" || key == "propertyNames") {
            Load(member);
        } else if (key == "additionalProperties") {
            if (member != Value(false)) Load(member);
        } else {
            throw std::logic_error("schema: keyword '" + key + "' is not implemented");
        }
    }
}

const Object& Schema::Resolve(const Object& schema) const {
    constexpr std::string_view kDefs = "#/$defs/";
    const std::string& target = Text(schema.at("$ref"));
    const Value* defs = Find(std::get<Object>(m_root.data), "$defs");
    const Value* found = defs && target.starts_with(kDefs) ? Find(std::get<Object>(defs->data), target.substr(kDefs.size())) : nullptr;
    if (!found) throw std::logic_error("schema: '" + target + "' does not exist");
    return std::get<Object>(found->data);
}

std::string Schema::Title(const Object& schema) const {
    if (const Value* title = Find(schema, "title")) return Text(*title);
    return schema.contains("$ref") ? Title(Resolve(schema)) : "?";
}

/// One walk over a value. A problem also carries what kind of rule was broken, to find out which branch
/// of a `oneOf` the author meant.
struct Schema::Visit {
    enum class Rule { Other, Required, Const, Type };
    struct Broken {
        Problem problem;
        Rule rule;
    };

    const Schema& schema;
    std::vector<Broken> broken;
    std::vector<Reference> references;
    bool named = false;  ///< A field has the one value that it must have here, such as a `kind`.

    void Report(const std::string& path, std::string message, Rule rule = Rule::Other) {
        broken.push_back({{path, std::move(message)}, rule});
    }

    void Check(const Object& rules, const Value& value, const std::string& path) {
        if (rules.contains("$ref")) Check(schema.Resolve(rules), value, path);
        if (const Value* type = Find(rules, "type"); type && !HasType(value, Text(*type))) {
            Report(path, std::string("must be ") + TypeWish(Text(*type)) + ", not " + TypeName(value), Rule::Type);
            return;
        }
        if (const Value* wanted = Find(rules, "const")) {
            if (value == *wanted) named = true;
            else Report(path, "must be " + json::WriteCanonical(*wanted), Rule::Const);
        }
        if (const Value* options = Find(rules, "enum")) {
            const auto& list = std::get<Array>(options->data);
            if (std::find(list.begin(), list.end(), value) == list.end()) {
                std::vector<std::string> names;
                for (const Value& option : list) names.push_back(Text(option));
                Report(path, "must be one of: " + Join(names));
            }
        }
        if (value.IsNumber()) CheckNumber(rules, value, path);
        if (value.IsString()) CheckText(rules, Text(value), path);
        if (const auto* array = std::get_if<Array>(&value.data)) CheckArray(rules, *array, path);
        if (const auto* object = std::get_if<Object>(&value.data)) CheckObject(rules, *object, path);
        if (const Value* branches = Find(rules, "oneOf")) CheckOneOf(std::get<Array>(branches->data), value, path);
    }

    void CheckNumber(const Object& rules, const Value& value, const std::string& path) {
        const double number = Number(value);
        if (const Value* limit = Find(rules, "minimum"); limit && number < Number(*limit)) Report(path, "must be at least " + Limit(*limit));
        if (const Value* limit = Find(rules, "maximum"); limit && number > Number(*limit)) Report(path, "must be at most " + Limit(*limit));
        if (const Value* limit = Find(rules, "exclusiveMinimum"); limit && number <= Number(*limit)) {
            Report(path, "must be greater than " + Limit(*limit));
        }
    }

    void CheckText(const Object& rules, const std::string& text, const std::string& path) {
        if (const Value* limit = Find(rules, "minLength"); limit && static_cast<double>(Length(text)) < Number(*limit)) {
            Report(path, "must have at least " + Limit(*limit) + " characters");
        }
        if (const Value* limit = Find(rules, "maxLength"); limit && static_cast<double>(Length(text)) > Number(*limit)) {
            Report(path, "must have at most " + Limit(*limit) + " characters");
            return;  // the pattern is not tried on text of any size
        }
        if (const Value* pattern = Find(rules, "pattern"); pattern && !std::regex_search(text, schema.m_patterns.at(Text(*pattern)))) {
            Report(path, "'" + text + "' does not have the form " + Text(*pattern));
        }
        if (const Value* kind = Find(rules, "x-ref")) {
            const Value* components = Find(rules, "x-components");
            const Value* least = Find(rules, "x-least");
            references.push_back({path, Text(*kind), text, components ? static_cast<int>(Number(*components)) : 0,
                                  least ? std::optional(Number(*least)) : std::nullopt});
        }
    }

    void CheckArray(const Object& rules, const Array& array, const std::string& path) {
        const double size = static_cast<double>(array.size());
        const Value* least = Find(rules, "minItems");
        const Value* most = Find(rules, "maxItems");
        if (least && most && *least == *most && size != Number(*least)) {
            Report(path, "must have " + Limit(*least) + " items, not " + std::to_string(array.size()));
        } else if (least && size < Number(*least)) {
            Report(path, "must have at least " + Limit(*least) + " items");
        } else if (most && size > Number(*most)) {
            Report(path, "must have at most " + Limit(*most) + " items");
            return;
        }
        if (rules.contains("uniqueItems")) {
            for (size_t i = 0; i < array.size(); ++i) {
                if (std::find(array.begin(), array.begin() + static_cast<std::ptrdiff_t>(i), array[i]) != array.begin() + static_cast<std::ptrdiff_t>(i)) {
                    Report(Step(path, i), "is repeated");
                }
            }
        }
        if (rules.contains("x-ascending")) {
            for (size_t i = 1; i < array.size(); ++i) {
                if (!Ascending(array[i - 1], array[i])) Report(path, "must go from the smallest to the largest");
            }
        }
        if (const Value* items = Find(rules, "items")) {
            for (size_t i = 0; i < array.size(); ++i) Check(std::get<Object>(items->data), array[i], Step(path, i));
        }
    }

    void CheckObject(const Object& rules, const Object& object, const std::string& path) {
        if (const Value* required = Find(rules, "required")) {
            for (const Value& name : std::get<Array>(required->data)) {
                if (!object.contains(Text(name))) Report(path, "'" + Text(name) + "' is missing", Rule::Required);
            }
        }
        if (const Value* least = Find(rules, "minProperties"); least && static_cast<double>(object.size()) < Number(*least)) {
            Report(path, "must have at least " + Limit(*least) + " fields");
        }
        const Value* properties = Find(rules, "properties");
        const Value* others = Find(rules, "additionalProperties");
        const Value* names = Find(rules, "propertyNames");
        for (const auto& [key, member] : object) {
            const std::string inner = Step(path, key);
            if (names) Check(std::get<Object>(names->data), Value(key), inner);
            const Value* known = properties ? Find(std::get<Object>(properties->data), key) : nullptr;
            if (known) {
                Check(std::get<Object>(known->data), member, inner);
            } else if (others) {
                if (others->IsBool()) Report(inner, "is not a field of the format");
                else Check(std::get<Object>(others->data), member, inner);
            }
        }
    }

    /// How far a branch is from the value: 3 another type, 2 another `kind`, 1 a field missing, 0 only details.
    static int Distance(const std::vector<Broken>& broken, const std::string& path) {
        int distance = 0;
        for (const Broken& b : broken) {
            const bool here = b.problem.path == path;
            const bool child = b.problem.path.rfind('/') == path.size() && b.problem.path.starts_with(path);
            if (here && b.rule == Rule::Type) distance = std::max(distance, 3);
            if (child && b.rule == Rule::Const) distance = std::max(distance, 2);
            if (here && b.rule == Rule::Required) distance = std::max(distance, 1);
        }
        return distance;
    }

    void CheckOneOf(const Array& branches, const Value& value, const std::string& path) {
        std::vector<Visit> tried;
        std::vector<std::string> titles;
        size_t fitting = 0, fits = 0;
        for (const Value& branch : branches) {
            Visit& visit = tried.emplace_back(Visit{schema, {}, {}, false});
            visit.Check(std::get<Object>(branch.data), value, path);
            titles.push_back(schema.Title(std::get<Object>(branch.data)));
            if (visit.broken.empty()) {
                fits = tried.size() - 1;
                ++fitting;
            }
        }
        if (fitting == 1) {
            references.insert(references.end(), tried[fits].references.begin(), tried[fits].references.end());
            return;
        }
        if (fitting > 1) {
            Report(path, "fits more than one of: " + Join(titles));
            return;
        }
        // Speak about the branch that was meant, when only one comes closest.
        std::vector<int> distances;
        for (const Visit& visit : tried) distances.push_back(visit.named ? -1 : Distance(visit.broken, path));
        const auto closest = std::min_element(distances.begin(), distances.end());
        if (*closest < 3 && std::count(distances.begin(), distances.end(), *closest) == 1) {
            const std::vector<Broken>& meant = tried[static_cast<size_t>(closest - distances.begin())].broken;
            broken.insert(broken.end(), meant.begin(), meant.end());
        } else {
            Report(path, "must be one of: " + Join(titles));
        }
    }
};

Schema::Result Schema::Check(const Value& value) const {
    Visit visit{*this, {}, {}, false};
    visit.Check(std::get<Object>(m_root.data), value, "");
    Result result;
    for (Visit::Broken& b : visit.broken) result.problems.push_back(std::move(b.problem));
    result.references = std::move(visit.references);
    return result;
}

}  // namespace uzvfx::package
